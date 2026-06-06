---
name: claude-code-third-party-cache-fix
description: |
  修复 Claude Code 使用第三方 API（DeepSeek/Kimi/智谱等）时 prompt caching 完全失效的问题。
  触发条件：(1) ANTHROPIC_BASE_URL 指向非 Anthropic 官方端点，(2) 缓存命中率接近 0%，
  (3) token 消耗异常高，(4) 响应延迟显著长于预期。根因是 Claude Code 在 system prompt 开头
  注入动态变化的 x-anthropic-billing-header（含 cch 哈希），破坏第三方 API 的 prefix-based
  提示缓存机制。
author: Claude Code
version: 1.0.0
date: 2026-05-30
---

# Claude Code 第三方 API 缓存修复

## Problem

Claude Code 接入 DeepSeek、Kimi、智谱等第三方 Anthropic 兼容 API 时，prompt caching 命中率极低（接近 0%），导致：
- Token 消耗相比原生 Anthropic API 暴涨 10 倍以上
- 每次请求延迟增加 5-10 倍
- 费用远超预期

## Context / Trigger Conditions

诊断条件：
- `ANTHROPIC_BASE_URL` 指向非 Anthropic 官方端点（如 `https://api.deepseek.com/anthropic`）
- 缓存命中 read tokens 接近 0 或远低于 cache creation tokens
- 使用相同 system prompt 多次请求，但每次都无法命中缓存
- 切换到 Anthropic 官方 API 后缓存恢复正常

## Root Cause

Claude Code v2.1.23+ 在**每次请求的 system prompt 最开头**注入动态计费头：

```
x-anthropic-billing-header: cc_version=2.1.158; cc_entrypoint=claude-code; cch=xxxxx
```

其中 `cch` 值和版本号后缀哈希**每个会话/每次请求都会变化**。

Anthropic 官方 API 服务端会自动剥离此头部，不影响缓存。但第三方 API（DeepSeek 等）使用**前缀逐字节匹配**机制实现 prompt caching — system prompt 开头任何字节变化都会导致整个前缀不匹配，缓存完全失效。

## Solution

在 `~/.claude/settings.json` 的 `env` 段中禁用此归属头：

```json
{
  "env": {
    "CLAUDE_CODE_ATTRIBUTION_HEADER": "0"
  }
}
```

或设置系统环境变量：

```bash
export CLAUDE_CODE_ATTRIBUTION_HEADER=0
```

**重启 Claude Code 后生效。**

## Verification

修复后单次请求的对比数据（第三方 API 实测）：

| 指标 | 修复前 | 修复后 |
|------|--------|--------|
| 缓存命中 tokens | ~512 | ~68,000 |
| 单次费用 | $0.204 | $0.021 |
| 响应延迟 | 17.5s | 2.1s |

## Notes

- 该头部仅供 Anthropic 内部统计使用，禁用它**不影响任何功能**
- 部分第三方提供商（DeepSeek 最新版本、Moonshot 等）已在服务端过滤此头，可能不需要手动禁用
- Claude Code v2.1.42 做了部分修复（`cch` 固定为 `00000`），但核心的版本号动态哈希问题在非 Anthropic API 上依然存在
- 仅影响通过 OpenAI/Anthropic 兼容接口使用第三方模型的用户，Anthropic 官方 API 用户无需处理
- 此环境变量同样适用于其他兼容 Anthropic 协议的第三方 API 提供商

## See also

- 项目设置文件：`C:\Users\Yxh\.claude\settings.json`
- Claude Code 官方文档中未公开此环境变量

## References

- [CSDN: Claude CLI 缓存陷阱：为什么用第三方模型时 token 会暴涨 10 倍？](https://blog.csdn.net/weixin_41719705/article/details/161306822)
- [Linux Do: Claude Code 增加主动混淆导致 API 缓存失效问题解决方法](https://linux.do/t/topic/2049973)
- [Sigmarising: Claude Code 真的对非 Claude 模型缓存不友好吗？](https://sigmarising.github.io/posts/20260427-tech-claude-code-3rd-llm-prompt-cache-friendly-or-not/)
- [WeChat Article: Claude Code 悄悄"加料"，缓存命中率从 90% 跌到 0%](http://mp.weixin.qq.com/s?__biz=MzcxMDA5NzI4MA==&mid=2247484229&idx=1&sn=b5fe1fa5d88de806c84775f133ac18df)
