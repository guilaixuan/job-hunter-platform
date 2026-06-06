"""
模拟岗位数据生成器

为开发和演示环境生成真实感岗位数据，覆盖5个主流招聘平台，
包含完整的岗位信息、职责描述、任职要求、福利待遇、公司信息等。

使用方式:
    python -m src.infrastructure.data.fixtures
"""

from __future__ import annotations

import asyncio
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from uuid import uuid4

# Fix Windows GBK encoding issues in logging
if sys.platform == "win32":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    os.environ.setdefault("PYTHONUTF8", "1")

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from src.config import settings

# ---------------------------------------------------------------------------
# 真实感岗位模板数据
# ---------------------------------------------------------------------------

PLATFORMS = ["boss", "zhilian", "qiancheng", "lagou", "shixiseng"]

CITIES = [
    ("北京", "朝阳区"), ("北京", "海淀区"), ("北京", "西城区"),
    ("上海", "浦东新区"), ("上海", "徐汇区"), ("上海", "静安区"),
    ("广州", "天河区"), ("广州", "海珠区"),
    ("深圳", "南山区"), ("深圳", "福田区"), ("深圳", "宝安区"),
    ("杭州", "余杭区"), ("杭州", "西湖区"), ("杭州", "滨江区"),
    ("成都", "高新区"), ("成都", "武侯区"),
    ("武汉", "洪山区"), ("武汉", "光谷"),
    ("南京", "鼓楼区"), ("南京", "雨花台区"),
    ("西安", "雁塔区"), ("西安", "高新区"),
    ("苏州", "工业园区"),
]

COMPANIES = [
    # (公司名, 规模, 行业)
    ("字节跳动", "10000人以上", "互联网/移动互联网"),
    ("腾讯", "10000人以上", "互联网/社交网络"),
    ("阿里巴巴", "10000人以上", "互联网/电商"),
    ("美团", "10000人以上", "互联网/生活服务"),
    ("小红书", "5000-9999人", "互联网/内容社区"),
    ("B站", "5000-9999人", "互联网/视频娱乐"),
    ("京东", "10000人以上", "互联网/电商物流"),
    ("滴滴", "5000-9999人", "互联网/出行"),
    ("快手", "10000人以上", "互联网/短视频"),
    ("拼多多", "10000人以上", "互联网/电商"),
    ("蚂蚁集团", "10000人以上", "金融科技"),
    ("米哈游", "5000-9999人", "游戏/互联网"),
    ("网易", "10000人以上", "互联网/游戏"),
    ("蔚来汽车", "10000人以上", "新能源汽车"),
    ("理想汽车", "5000-9999人", "新能源汽车"),
    ("商汤科技", "1000-4999人", "人工智能"),
    ("科大讯飞", "10000人以上", "人工智能/语音"),
    ("旷视科技", "1000-4999人", "人工智能/计算机视觉"),
    ("华为", "10000人以上", "通信/IT"),
    ("小米", "10000人以上", "智能硬件/互联网"),
    ("OPPO", "10000人以上", "智能硬件"),
    ("VIVO", "10000人以上", "智能硬件"),
    ("大疆创新", "5000-9999人", "无人机/机器人"),
    ("寒武纪", "1000-4999人", "AI芯片"),
    ("地平线", "1000-4999人", "自动驾驶/AI"),
    ("深信服", "5000-9999人", "网络安全/云计算"),
    ("奇安信", "5000-9999人", "网络安全"),
    ("用友网络", "10000人以上", "企业服务/SaaS"),
    ("金蝶软件", "5000-9999人", "企业服务/SaaS"),
    ("贝壳找房", "10000人以上", "互联网/房产"),
]

JOB_TITLES = [
    # 技术类 - 软件开发
    ("后端开发工程师（应届生）", "fulltime", [
        "负责服务端业务逻辑开发与维护",
        "参与系统架构设计和技术方案评审",
        "编写高质量代码，保证系统稳定性和性能",
        "与前端、测试团队紧密配合完成产品迭代",
        "参与技术分享和代码评审，持续优化代码质量",
    ], [
        "统招本科及以上学历，计算机相关专业",
        "熟悉至少一种后端开发语言（Python/Java/Go/C++）",
        "了解常用数据结构和算法",
        "有项目经验或实习经验者优先",
        "具有良好的学习能力和团队协作精神",
    ]),
    ("前端开发工程师（校招）", "fulltime", [
        "负责Web前端页面的开发与维护",
        "参与前端技术选型和架构设计",
        "优化前端性能和用户体验",
        "与设计、后端团队紧密配合",
        "跟踪前端技术发展，持续改进开发流程",
    ], [
        "统招本科及以上学历，计算机相关专业",
        "熟悉 HTML5、CSS3、JavaScript/TypeScript",
        "了解 React/Vue 等主流框架",
        "对用户体验和交互设计有热情",
        "有个人作品或开源贡献者优先",
    ]),
    ("算法工程师（NLP方向）", "fulltime", [
        "参与自然语言处理相关算法研发",
        "负责文本分类、情感分析、信息抽取等任务",
        "跟踪 NLP 前沿技术，推动技术落地",
        "与产品、工程团队配合，将算法转化为产品功能",
        "撰写技术文档和专利",
    ], [
        "硕士及以上学历，计算机/数学/统计相关专业",
        "扎实的机器学习/深度学习基础",
        "熟悉 PyTorch/TensorFlow 等框架",
        "有 ACL/EMNLP/NAACL 等论文发表经验优先",
        "良好的数学基础和英文文献阅读能力",
    ]),
    ("数据分析师", "fulltime", [
        "负责业务数据的采集、清洗和分析",
        "构建数据指标体系和可视化看板",
        "通过数据洞察驱动业务决策",
        "撰写数据分析报告，为管理层提供决策支持",
        "参与数据仓库建设和ETL流程优化",
    ], [
        "统招本科及以上学历，统计学/数学/计算机相关专业",
        "熟练使用 SQL、Python/R 进行数据分析",
        "了解常见的数据可视化工具（Tableau/FineBI等）",
        "逻辑思维清晰，数据敏感度高",
        "有数据分析相关实习经验者优先",
    ]),
    ("产品经理（校招）", "fulltime", [
        "参与产品规划和需求分析",
        "撰写产品需求文档和原型设计",
        "协调设计、开发、测试团队推动产品迭代",
        "跟踪产品上线后的数据表现和用户反馈",
        "进行竞品分析和市场调研",
    ], [
        "统招本科及以上学历，专业不限",
        "对互联网产品有热情和理解",
        "具备良好的逻辑思维和表达能力",
        "有产品实习经验或个人项目经验优先",
        "熟练使用 Axure/Figma 等原型工具",
    ]),
    ("测试开发工程师", "fulltime", [
        "参与自动化测试框架的设计与开发",
        "编写测试用例和测试脚本",
        "参与 CI/CD 流水线的建设和维护",
        "进行性能测试和压力测试",
        "跟踪缺陷生命周期，推动问题解决",
    ], [
        "统招本科及以上学历，计算机相关专业",
        "熟悉至少一种编程语言（Python/Java/Shell）",
        "了解软件测试流程和方法",
        "细致耐心，有强烈的好奇心",
        "有自动化测试项目经验者优先",
    ]),
    ("iOS开发工程师（应届生）", "fulltime", [
        "负责iOS客户端功能开发和维护",
        "参与移动端架构设计和优化",
        "保证应用的稳定性和流畅度",
        "与设计团队协作实现优秀的用户体验",
        "关注iOS新技术发展并推动落地",
    ], [
        "统招本科及以上学历，计算机相关专业",
        "熟悉 Swift/Objective-C 编程语言",
        "了解 iOS 开发框架和常用设计模式",
        "有上架 App Store 的应用作品优先",
        "对 Apple 设计规范有理解",
    ]),
    ("Android开发工程师（校招）", "fulltime", [
        "负责Android客户端功能开发和维护",
        "参与客户端性能优化和组件化建设",
        "编写单元测试保证代码质量",
        "与后端团队协作完成接口设计",
        "跟踪Android新技术发展",
    ], [
        "统招本科及以上学历，计算机相关专业",
        "熟悉 Java/Kotlin 编程语言",
        "了解 Android 四大组件和常用框架",
        "有实际项目开发经验者优先",
        "了解 Material Design 设计规范",
    ]),
    ("运维开发工程师（SRE）", "fulltime", [
        "负责线上服务的稳定性保障",
        "设计和开发自动化运维平台",
        "参与容器化和微服务架构建设",
        "进行故障排查和性能优化",
        "编写运维文档和应急预案",
    ], [
        "统招本科及以上学历，计算机/网络相关专业",
        "熟悉 Linux 系统，掌握 Shell 脚本",
        "了解 Docker/Kubernetes 容器技术",
        "有 Python/Go 开发能力",
        "了解常见监控和日志系统",
    ]),
    ("安全工程师", "fulltime", [
        "参与安全漏洞的发现和修复",
        "进行安全代码审计和渗透测试",
        "建设和维护安全监控体系",
        "跟踪安全威胁情报和漏洞通告",
        "参与安全培训和意识推广",
    ], [
        "统招本科及以上学历，信息安全/计算机相关专业",
        "了解常见 Web 安全漏洞和攻防技术",
        "有 CTF 竞赛经验者优先",
        "熟悉至少一种编程语言",
        "对安全技术有浓厚兴趣",
    ]),
    # 非技术类
    ("运营专员（校招）", "fulltime", [
        "负责用户增长和活跃度提升",
        "策划和执行线上运营活动",
        "分析运营数据并输出优化建议",
        "管理社区和社交媒体账号",
        "协助进行用户调研和竞品分析",
    ], [
        "统招本科及以上学历，专业不限",
        "对互联网运营有理解和热情",
        "具备良好的数据分析能力",
        "有较好的文案撰写能力",
        "有校园社团或自媒体运营经验优先",
    ]),
    ("市场营销管培生", "fulltime", [
        "参与品牌营销活动的策划与执行",
        "进行市场调研和竞品分析",
        "管理线上线下营销渠道",
        "跟踪营销活动效果并进行优化",
        "协助制定品牌传播策略",
    ], [
        "统招本科及以上学历，市场营销/管理类相关专业",
        "具备良好的沟通和策划能力",
        "对互联网营销有理解",
        "有营销策划相关实习经验优先",
        "熟练使用Office办公软件",
    ]),
    ("UI/UX设计师（应届生）", "fulltime", [
        "负责产品界面的视觉设计",
        "参与设计规范和组件库建设",
        "进行用户研究和可用性测试",
        "与产品、开发团队协作完成设计方案",
        "跟踪设计趋势，持续优化产品体验",
    ], [
        "统招本科及以上学历，设计类相关专业",
        "熟练使用 Figma/Sketch/PS 等设计工具",
        "有完整的设计作品集",
        "对交互设计和用户体验有理解",
        "了解前端开发的基本概念",
    ]),
    ("HR管培生", "fulltime", [
        "参与招聘流程和人才选拔",
        "协助员工培训和人才发展项目",
        "参与绩效考核和薪酬福利管理",
        "组织企业文化和员工活动",
        "协助HR系统建设和流程优化",
    ], [
        "统招本科及以上学历，人力资源/心理学相关专业",
        "具备良好的沟通和人际交往能力",
        "细致负责，有较强的组织能力",
        "了解劳动法律法规",
        "有人力资源相关实习经验优先",
    ]),
    ("财务管培生", "fulltime", [
        "参与日常财务核算和报表编制",
        "协助预算管理和成本控制",
        "参与税务申报和财务审计",
        "进行财务数据分析和经营分析",
        "协助财务系统建设和流程优化",
    ], [
        "统招本科及以上学历，财务/会计/审计相关专业",
        "熟练使用 Excel 和财务软件",
        "了解中国企业会计准则",
        "细致严谨，数据敏感度高",
        "有会计师事务所实习经验优先",
    ]),
    # 实习类
    ("后端开发实习生", "intern", [
        "协助完成服务端功能模块开发",
        "参与接口文档的编写和维护",
        "在导师指导下完成单元测试编写",
        "参与日常代码评审",
    ], [
        "本科及以上在读，计算机相关专业",
        "熟悉至少一种编程语言",
        "保证每周至少4天，连续实习3个月以上",
        "对技术有热情和学习动力",
    ]),
    ("前端开发实习生", "intern", [
        "协助完成前端页面开发",
        "参与组件库的维护",
        "在导师指导下进行Bug修复",
        "学习和使用前端新技术",
    ], [
        "本科及以上在读，计算机相关专业",
        "了解 HTML/CSS/JavaScript",
        "保证每周至少4天，连续实习3个月以上",
        "有个人项目或作品优先",
    ]),
    ("产品实习生", "intern", [
        "协助产品经理进行需求调研",
        "参与原型设计和交互优化",
        "整理和分析用户反馈",
        "协助撰写产品文档",
    ], [
        "本科及以上在读，专业不限",
        "对互联网产品有热情",
        "保证每周至少4天，连续实习3个月以上",
        "有校园项目经验优先",
    ]),
    ("数据分析实习生", "intern", [
        "协助进行业务数据的提取和分析",
        "参与数据报表的制作和维护",
        "在导师指导下完成专项分析任务",
        "参与数据质量监控",
    ], [
        "本科及以上在读，统计学/数学/计算机相关专业",
        "熟练使用 SQL 和 Excel",
        "保证每周至少4天，连续实习3个月以上",
        "有数据分析经验优先",
    ]),
    ("算法实习生（CV方向）", "intern", [
        "参与计算机视觉相关算法研发",
        "协助进行数据标注和模型训练",
        "跟踪实验并撰写实验报告",
        "参与技术论文的复现",
    ], [
        "硕士及以上在读，计算机/数学/AI相关专业",
        "熟悉 PyTorch/TensorFlow",
        "保证每周至少4天，连续实习4个月以上",
        "有论文发表经验优先",
    ]),
]

BENEFITS_POOL = [
    "五险一金", "补充医疗保险", "定期体检", "带薪年假", "弹性工作",
    "免费三餐", "健身房", "下午茶", "交通补贴", "住房补贴",
    "股票期权", "年终奖", "团建旅游", "节日福利", "远程办公",
    "技术培训", "导师制", "应届生培养", "落户支持", "租房优惠",
]

TAGS_POOL = [
    "校招", "应届生", "高薪", "技术氛围好", "成长快",
    "扁平管理", "大牛云集", "核心团队", "业务稳定", "新业务",
    "独角兽", "上市公司", "外企风格", "小而美",
]

# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------


def _random_salary(base_min: int = 8) -> tuple[int, int]:
    """生成随机薪资区间（K/月）"""
    min_s = random.randint(base_min, base_min + 10)
    max_s = min_s + random.randint(2, 15)
    return (min_s, max_s)


def _random_benefits() -> list[str]:
    """随机生成福利列表"""
    n = random.randint(3, 8)
    return random.sample(BENEFITS_POOL, n)


def _random_tags() -> list[str]:
    """随机生成标签列表"""
    n = random.randint(2, 5)
    return random.sample(TAGS_POOL, n)


def _random_posted_at() -> datetime:
    """生成随机发布时间（过去30天内）"""
    days_ago = random.randint(0, 30)
    hours_ago = random.randint(0, 23)
    return datetime.now(timezone.utc) - timedelta(days=days_ago, hours=hours_ago)


# ---------------------------------------------------------------------------
# 数据生成主逻辑
# ---------------------------------------------------------------------------


def generate_jobs(count: int = 60) -> list[dict]:
    """生成指定数量的模拟岗位数据。

    Args:
        count: 要生成的岗位数量（默认60）

    Returns:
        岗位数据字典列表
    """
    jobs = []
    for i in range(count):
        platform = random.choice(PLATFORMS)
        platform_id = f"{platform}_{random.randint(1000000, 9999999)}_{i}"

        # 随机选择岗位模板
        template = random.choice(JOB_TITLES)
        title, job_type, responsibilities_list, requirements_list = template

        # 随机选择公司和城市
        company_name, company_size, company_industry = random.choice(COMPANIES)
        city, district = random.choice(CITIES)

        # 生成薪资
        salary_min, salary_max = _random_salary(
            base_min=6 if job_type == "intern" else 10
        )

        # 生成完整地点
        location = f"{city}·{district}"

        # 生成描述文本（用于搜索）
        desc_parts = []
        desc_parts.append(f"【岗位职责】")
        for r in responsibilities_list:
            desc_parts.append(f"- {r}")
        desc_parts.append("")
        desc_parts.append(f"【任职要求】")
        for r in requirements_list:
            desc_parts.append(f"- {r}")
        description_raw = "\n".join(desc_parts)

        posted_at = _random_posted_at()
        now = datetime.now(timezone.utc)

        job = {
            "id": uuid4(),
            "platform": platform,
            "platform_id": platform_id,
            "title": title,
            "company": company_name,
            "salary_min": salary_min,
            "salary_max": salary_max,
            "salary_unit": "monthly",
            "location": location,
            "city": city,
            "district": district,
            "experience_required": random.choice(["应届生", "不限", "1年以下", "1-3年"]),
            "education_required": random.choice(["本科", "本科及以上", "硕士及以上", "大专及以上"]),
            "job_type": job_type,
            "tags": _random_tags(),
            "description_raw": description_raw,
            "description_clean": description_raw,
            "responsibilities": "\n".join(f"- {r}" for r in responsibilities_list),
            "requirements": "\n".join(f"- {r}" for r in requirements_list),
            "benefits": _random_benefits(),
            "company_size": company_size,
            "company_industry": company_industry,
            "url": f"https://www.{platform}.com/jobs/{platform_id}",
            "is_active": True,
            "is_verified": True,
            "posted_at": posted_at,
            "fetched_at": now,
            "created_at": now,
            "updated_at": now,
        }
        jobs.append(job)

    return jobs


async def load_fixtures(count: int = 60) -> dict[str, int]:
    """将模拟岗位数据加载到数据库。

    使用原始 SQL INSERT ... ON CONFLICT DO NOTHING 进行批量插入，
    避免覆盖已有的真实数据。

    Args:
        count: 要生成的岗位数量

    Returns:
        统计字典: {total, inserted, skipped}
    """
    from sqlalchemy import text

    # Use a separate engine with echo=False to avoid GBK encoding crashes on Windows
    _db_url = settings.database_url
    if _db_url.startswith("postgresql://"):
        _db_url = _db_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    _engine = create_async_engine(_db_url, echo=False, pool_size=5, max_overflow=5)
    _factory = async_sessionmaker(bind=_engine, class_=AsyncSession, expire_on_commit=False)

    jobs = generate_jobs(count)
    total = len(jobs)
    inserted = 0
    skipped = 0

    import json as _json

    async with _factory() as db:
        for i, job in enumerate(jobs):
            try:
                stmt = text("""
                    INSERT INTO jobs (
                        id, platform, platform_id, title, company,
                        salary_min, salary_max, salary_unit,
                        location, city, district,
                        experience_required, education_required, job_type,
                        tags, description_raw, description_clean,
                        responsibilities, requirements, benefits,
                        company_size, company_industry, url,
                        is_active, is_verified,
                        posted_at, fetched_at, created_at, updated_at
                    ) VALUES (
                        :id, :platform, :platform_id, :title, :company,
                        :salary_min, :salary_max, :salary_unit,
                        :location, :city, :district,
                        :experience_required, :education_required, :job_type,
                        :tags, :description_raw, :description_clean,
                        :responsibilities, :requirements, :benefits,
                        :company_size, :company_industry, :url,
                        :is_active, :is_verified,
                        :posted_at, :fetched_at, :created_at, :updated_at
                    )
                    ON CONFLICT (platform, platform_id) DO NOTHING
                """)

                result = await db.execute(stmt, {
                    "id": str(job["id"]),
                    "platform": job["platform"],
                    "platform_id": job["platform_id"],
                    "title": job["title"],
                    "company": job["company"],
                    "salary_min": job["salary_min"],
                    "salary_max": job["salary_max"],
                    "salary_unit": job["salary_unit"],
                    "location": job["location"],
                    "city": job["city"],
                    "district": job["district"],
                    "experience_required": job["experience_required"],
                    "education_required": job["education_required"],
                    "job_type": job["job_type"],
                    "tags": _json.dumps(job["tags"], ensure_ascii=False),
                    "description_raw": job["description_raw"],
                    "description_clean": job["description_clean"],
                    "responsibilities": job["responsibilities"],
                    "requirements": job["requirements"],
                    "benefits": _json.dumps(job["benefits"], ensure_ascii=False),
                    "company_size": job["company_size"],
                    "company_industry": job["company_industry"],
                    "url": job["url"],
                    "is_active": bool(job["is_active"]),
                    "is_verified": bool(job["is_verified"]),
                    "posted_at": job["posted_at"],
                    "fetched_at": job["fetched_at"],
                    "created_at": job["created_at"],
                    "updated_at": job["updated_at"],
                })

                if result.rowcount and result.rowcount > 0:
                    inserted += 1
                else:
                    skipped += 1

            except Exception:
                skipped += 1

        await db.commit()

    await _engine.dispose()
    return {"total": total, "inserted": inserted, "skipped": skipped}


# ---------------------------------------------------------------------------
# CLI 入口
# ---------------------------------------------------------------------------


async def main() -> None:
    """命令行入口：生成并加载模拟岗位数据"""
    print("=" * 60)
    print("  岗位模拟数据生成器")
    print("=" * 60)
    print()
    print("正在生成 60 条模拟岗位数据...")

    result = await load_fixtures(count=60)

    print()
    print(f"  总计生成: {result['total']} 条")
    print(f"  成功插入: {result['inserted']} 条")
    print(f"  跳过(已存在): {result['skipped']} 条")
    print()
    print("=" * 60)
    print("  数据加载完成！现在可以打开前端查看岗位列表")
    print("  http://localhost:3000/jobs")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
