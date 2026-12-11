"""OpenAI-compatible LLM 客户端。

- 不绑定单一厂商，base_url/api_key/model/timeout 全部来自环境变量。
- 结构化输出：要求 JSON，Pydantic 校验失败允许一次修复重试，再失败安全报错。
- 瞬时错误（网络/5xx/超时）有限次数指数退避；校验错误不盲目重试。
- 未配置时显式返回 NOT_CONFIGURED，绝不伪造结果。
"""
from __future__ import annotations

import json
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.core.errors import ExternalServiceError
from app.core.metrics import LLM_CALLS, LLM_LATENCY

T = TypeVar("T", bound=BaseModel)

TRANSIENT_STATUS = {408, 409, 429, 500, 502, 503, 504}


class LlmResult(BaseModel):
    content: str
    tokens_in: int = 0
    tokens_out: int = 0
    model: str = ""
    retries: int = 0


class LlmClient:
    """生产走真实 API；测试注入 fake llm_client。"""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None

    @property
    def configured(self) -> bool:
        return get_settings().llm_configured

    def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None:
            settings = get_settings()
            self._client = httpx.AsyncClient(
                base_url=settings.llm_base_url,
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                timeout=settings.llm_timeout_seconds,
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def chat(self, messages: list[dict[str, str]], agent: str = "orchestrator",
                   temperature: float = 0.3, max_tokens: int = 2000) -> LlmResult:
        """原始对话补全。未配置直接抛 ExternalServiceError(LLM_NOT_CONFIGURED)。"""
        settings = get_settings()
        if not settings.llm_configured:
            raise ExternalServiceError(
                "LLM 服务未配置，无法生成 AI 内容",
                code="LLM_NOT_CONFIGURED",
            )
        client = self._ensure_client()
        payload = {
            "model": settings.llm_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        retries = 0
        start = time.monotonic()
        last_err: Exception | None = None
        while retries <= settings.llm_max_retries:
            try:
                resp = await client.post("/chat/completions", json=payload)
                if resp.status_code in TRANSIENT_STATUS:
                    last_err = ExternalServiceError(
                        f"LLM 网关返回 {resp.status_code}", code="LLM_TIMEOUT"
                    )
                    retries += 1
                    await _backoff(retries)
                    continue
                resp.raise_for_status()
                body = resp.json()
                content = body["choices"][0]["message"]["content"] or ""
                usage = body.get("usage", {}) or {}
                LLM_CALLS.labels(agent=agent, outcome="ok").inc()
                LLM_LATENCY.labels(agent=agent).observe(time.monotonic() - start)
                return LlmResult(
                    content=content,
                    tokens_in=int(usage.get("prompt_tokens", 0)),
                    tokens_out=int(usage.get("completion_tokens", 0)),
                    model=settings.llm_model,
                    retries=retries,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_err = exc
                retries += 1
                LLM_CALLS.labels(agent=agent, outcome="timeout").inc()
                await _backoff(retries)
            except ExternalServiceError:
                raise
            except (httpx.HTTPStatusError, KeyError, IndexError, ValueError, TypeError) as exc:
                LLM_CALLS.labels(agent=agent, outcome="error").inc()
                raise ExternalServiceError(
                    f"LLM 调用失败: {type(exc).__name__}", code="LLM_CALL_FAILED"
                ) from exc
        LLM_CALLS.labels(agent=agent, outcome="error").inc()
        raise ExternalServiceError(
            f"LLM 瞬时错误重试 {retries} 次后仍失败: {type(last_err).__name__}",
            code="LLM_TIMEOUT",
        )

    async def structured(
        self,
        schema: type[T],
        system_prompt: str,
        user_prompt: str,
        agent: str = "orchestrator",
        temperature: float = 0.2,
    ) -> tuple[T, LlmResult]:
        """结构化输出 + Pydantic 校验 + 一次修复重试。校验错误不无限循环。"""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        result = await self.chat(messages, agent=agent, temperature=temperature)
        parsed = _try_parse(schema, result.content)
        if parsed is not None:
            return parsed, result

        # 一次修复重试：把校验错误反馈给模型
        retry_messages = messages + [
            {"role": "assistant", "content": result.content},
            {
                "role": "user",
                "content": (
                    "上面的输出不符合要求的 JSON 结构。"
                    f"校验错误：{_first_error(schema, result.content)}\n"
                    "请严格只输出符合结构的 JSON，不要输出任何其他文字。"
                ),
            },
        ]
        retry_result = await self.chat(retry_messages, agent=agent, temperature=0.0)
        parsed = _try_parse(schema, retry_result.content)
        if parsed is not None:
            retry_result.retries = result.retries + 1
            return parsed, retry_result

        raise ExternalServiceError(
            "LLM 结构化输出校验失败（含一次修复重试），已安全终止",
            code="LLM_INVALID_OUTPUT",
        )

    async def stream_chat(self, messages: list[dict[str, str]], agent: str = "orchestrator"):
        """SSE 流式对话，产出文本增量。"""
        settings = get_settings()
        if not settings.llm_configured:
            raise ExternalServiceError("LLM 服务未配置", code="LLM_NOT_CONFIGURED")
        client = self._ensure_client()
        payload = {
            "model": settings.llm_model,
            "messages": messages,
            "stream": True,
            "temperature": 0.4,
        }
        try:
            async with client.stream("POST", "/chat/completions", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                        delta = chunk["choices"][0].get("delta", {})
                        piece = delta.get("content")
                        if piece:
                            yield piece
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise ExternalServiceError(f"LLM 流式请求失败: {type(exc).__name__}", code="LLM_TIMEOUT") from exc


def _try_parse(schema: type[T], content: str) -> T | None:
    text = content.strip()
    if text.startswith("```"):
        # 剥离 markdown 代码围栏
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        return schema.model_validate_json(text)
    except (ValidationError, ValueError):
        try:
            return schema.model_validate(json.loads(text))
        except (ValidationError, ValueError, json.JSONDecodeError):
            return None


def _first_error(schema: type[T], content: str) -> str:
    text = content.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        schema.model_validate_json(text)
    except ValidationError as exc:
        return "; ".join(e["msg"] for e in exc.errors()[:3])
    return "无法解析为 JSON"


async def _backoff(retry_no: int) -> None:
    import asyncio

    await asyncio.sleep(min(2 ** retry_no * 0.5, 8))


def llm_client() -> LlmClient:
    return LlmClient()


__all__ = ["LlmClient", "LlmResult", "llm_client"]
