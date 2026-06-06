"""
简历PDF解析服务

使用 pdfplumber/PyPDF2 提取PDF文本，通过 DeepSeek AI
将非结构化简历文本转换为结构化的简历字段数据。

支持的PDF格式：
- 文本型PDF（直接提取）
- 扫描型PDF（需要OCR，暂不支持）
"""

from __future__ import annotations

import io
import json
import structlog
from typing import Any

from src.infrastructure.ai.deepseek_client import deepseek_client
from src.infrastructure.ai.cost_control import ai_cost_controller

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# PDF文本提取
# ---------------------------------------------------------------------------

RESUME_PARSE_PROMPT = """你是一位专业的简历解析专家。请从以下简历文本中提取结构化信息。

简历文本：
{resume_text}

请严格输出以下JSON格式（不要输出其他内容）：
{{
    "name": "姓名",
    "phone": "手机号（11位）",
    "email": "邮箱地址",
    "education": [
        {{"school": "学校名称", "degree": "学历（本科/硕士/博士）", "major": "专业", "start_date": "开始日期(YYYY-MM)", "end_date": "结束日期(YYYY-MM)", "gpa": "GPA或排名（可选）"}}
    ],
    "internships": [
        {{"company": "公司名称", "position": "职位", "start_date": "开始日期(YYYY-MM)", "end_date": "结束日期(YYYY-MM)", "description": "工作描述"}}
    ],
    "projects": [
        {{"name": "项目名称", "role": "担任角色", "tech_stack": ["技术栈"], "description": "项目描述"}}
    ],
    "skills": ["技能1", "技能2", ...],
    "awards": [
        {{"name": "奖项名称", "date": "获得日期(YYYY-MM)", "description": "奖项描述"}}
    ],
    "raw_markdown": "原始简历的Markdown格式版本"
}}

注意：
1. 如果某个字段没有信息，请使用空数组[]或空字符串""
2. 日期格式统一为YYYY-MM，如果只有年份则为YYYY
3. 尽可能提取完整信息，不要遗漏
4. skills字段请列出所有技能，包括编程语言、框架、工具等
"""


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """从PDF文件中提取纯文本。

    优先使用 pdfplumber（对中文支持更好），
    失败时回退到 pypdf。

    Args:
        file_bytes: PDF文件的原始字节数据

    Returns:
        提取到的文本内容

    Raises:
        ValueError: 无法提取文本时抛出
    """
    text = ""

    # 方案1：pdfplumber（中文支持好）
    try:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            pages_text = []
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    pages_text.append(page_text)
            text = "\n\n".join(pages_text)
            if text.strip():
                logger.info("pdf_text_extracted", engine="pdfplumber", length=len(text))
                return text
    except Exception as e:
        logger.warning("pdfplumber extraction failed, trying pypdf", error=str(e))

    # 方案2：pypdf（备选）
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(file_bytes))
        pages_text = []
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                pages_text.append(page_text)
        text = "\n\n".join(pages_text)
        if text.strip():
            logger.info("pdf_text_extracted", engine="pypdf", length=len(text))
            return text
    except Exception as e:
        logger.warning("pypdf extraction failed", error=str(e))

    if not text.strip():
        raise ValueError(
            "无法从PDF中提取文本。"
            "请确认PDF是文本格式（而非扫描图片），"
            "或尝试直接填写简历信息。"
        )

    return text


async def parse_resume_with_ai(resume_text: str) -> dict[str, Any]:
    """使用DeepSeek AI解析简历文本为结构化字段。

    通过AICostController进行缓存控制，相同简历文本
    72小时内返回缓存结果。

    Args:
        resume_text: PDF中提取的原始简历文本

    Returns:
        结构化简历数据字典，包含name/phone/email/education/
        internships/projects/skills/awards/raw_markdown字段
    """
    prompt = RESUME_PARSE_PROMPT.format(resume_text=resume_text[:6000])

    async def _call_ai(messages, model):  # noqa： ARG001
        """实际调用DeepSeek API"""
        response = await deepseek_client.chat(
            messages=messages,
            temperature=0.1,  # 低温度确保稳定输出
            max_tokens=4096,
        )

        content = response.get("choices", [{}])[0].get("message", {}).get("content", "")
        if not content:
            raise RuntimeError("DeepSeek返回了空内容")

        # 提取JSON（可能被```json ... ```包裹）
        try:
            # 尝试直接解析
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        # 尝试提取```json代码块
        import re
        match = re.search(r'```(?:json)?\s*\n?([\s\S]*?)\n?\s*```', content)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass

        # 尝试提取裸JSON
        match = re.search(r'\{[\s\S]*\}', content)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass

        raise RuntimeError(f"无法解析AI返回的JSON: {content[:500]}...")

    # 使用AICostController的三级缓存
    # 缓存键基于简历文本的前2000个字符
    cache_key = f"resume_parse:{hash(resume_text[:2000])}"

    try:
        result = await ai_cost_controller.get_or_compute(
            messages=[{"role": "user", "content": prompt}],
            model="deepseek-chat",
            compute_fn=_call_ai,
        )
        return result
    except Exception as e:
        logger.error("ai_resume_parse_failed", error=str(e))
        raise RuntimeError(f"AI简历解析失败: {e}") from e


async def parse_pdf_resume(file_bytes: bytes) -> dict[str, Any]:
    """完整的PDF简历解析流程。

    1. 从PDF提取原始文本
    2. 使用AI解析为结构化字段
    3. 返回结构化数据供用户确认

    Args:
        file_bytes: PDF文件字节数据

    Returns:
        结构化简历数据 + 原始文本 + 解析信息
    """
    # Step 1: 提取文本
    raw_text = extract_text_from_pdf(file_bytes)

    # Step 2: AI解析
    structured = await parse_resume_with_ai(raw_text)

    # Step 3: 组装返回
    return {
        "parsed": structured,
        "raw_text": raw_text,
        "text_length": len(raw_text),
        "parse_method": "ai_deepseek",
    }
