"""LLM 调用封装 — 支持 OpenAI / Azure OpenAI 兼容接口。"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Literal

from openai import AsyncAzureOpenAI, AsyncOpenAI

logger = logging.getLogger(__name__)


@dataclass
class LLMConfig:
    api_key: str
    base_url: str
    model: str = "gpt-4o"
    api_version: str | None = None  # Azure 专用
    azure_deployment: str | None = None  # Azure 专用
    max_tokens: int = 4096
    temperature: float = 0.1


class LLMClient:
    """统一的 LLM 调用客户端，自动判断是否为 Azure OpenAI。"""

    def __init__(self, config: LLMConfig) -> None:
        self._config = config
        self._is_azure = "azure.com" in (config.base_url or "").lower()
        self._client: AsyncOpenAI | AsyncAzureOpenAI = self._build_client()

    def _build_client(self) -> AsyncOpenAI | AsyncAzureOpenAI:
        cfg = self._config
        if self._is_azure:
            return AsyncAzureOpenAI(
                api_key=cfg.api_key,
                api_version=cfg.api_version or "2024-08-01-preview",
                azure_endpoint=cfg.base_url,
                max_retries=3,
            )
        return AsyncOpenAI(api_key=cfg.api_key, base_url=cfg.base_url, max_retries=3)

    @property
    def model_name(self) -> str:
        if self._is_azure and self._config.azure_deployment:
            return self._config.azure_deployment
        return self._config.model

    # ── 审查专用提示词模板 ────────────────────────────────────────

    REVIEW_SYSTEM_PROMPT = """你是一位资深代码审查专家。请对以下代码 diff 进行审查，重点关注：

## 审查维度
1. **正确性** — 是否存在逻辑错误、边界条件遗漏、并发问题？
2. **安全性** — SQL 注入、XSS、CSRF、路径遍历、敏感信息泄露、权限绕过？
3. **性能** — 不必要的循环、N+1 查询、内存泄漏、大对象复制？
4. **可维护性** — 命名、复杂度、重复代码、职责划分、错误处理是否恰当？
5. **规范** — 是否符合语言/框架的最佳实践和项目习惯？

## 输出格式
请以结构化形式输出，每条评论包含以下字段：
- **严重级别**: CRITICAL / WARNING / INFO
- **文件**: 文件路径
- **行号**: 代码行号（如适用）
- **问题**: 简短描述
- **建议**: 修改建议

如果未发现问题，请直接输出：✅ 本次审查未发现问题。"""

    @staticmethod
    def _build_diff_review_message(diff: str) -> str:
        return f"""请审查以下代码 diff：

```diff
{diff}
```"""

    # ── 核心调用 ──────────────────────────────────────────────────

    async def review_diff(self, diff: str) -> str:
        """对 diff 进行审查，返回审查意见文本。"""
        model = self.model_name
        logger.info("正在调用 LLM (model=%s) 进行代码审查 ...", model)
        resp = await self._client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": self.REVIEW_SYSTEM_PROMPT},
                {"role": "user", "content": self._build_diff_review_message(diff)},
            ],
            temperature=self._config.temperature,
            max_tokens=self._config.max_tokens,
        )
        result = resp.choices[0].message.content or ""
        usage = resp.usage
        if usage:
            logger.info(
                "Token 用量: prompt=%s completion=%s total=%s",
                usage.prompt_tokens,
                usage.completion_tokens,
                usage.total_tokens,
            )
        return result

    async def review_with_prompt(
        self, system_prompt: str, user_prompt: str
    ) -> str:
        """使用自定义 prompt 调用 LLM，用于多 Agent 扩展场景。"""
        model = self.model_name
        logger.info("使用自定义 prompt 调用 LLM (model=%s)", model)
        resp = await self._client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=self._config.temperature,
            max_tokens=self._config.max_tokens,
        )
        return resp.choices[0].message.content or ""
