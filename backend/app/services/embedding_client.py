"""Embedding 客户端（OpenAI-compatible /embeddings 接口）。"""
from __future__ import annotations

import httpx

from app.core.config import get_settings
from app.core.errors import ExternalServiceError


class EmbeddingClient:
    _instance: "EmbeddingClient | None" = None

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None

    @property
    def configured(self) -> bool:
        return get_settings().embedding_configured

    def _ensure(self) -> httpx.AsyncClient:
        if self._client is None:
            settings = get_settings()
            self._client = httpx.AsyncClient(
                base_url=settings.embedding_base_url,
                headers={"Authorization": f"Bearer {settings.embedding_api_key}"},
                timeout=30,
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """批量向量化。未配置时抛出明确的未配置错误。"""
        settings = get_settings()
        if not settings.embedding_configured:
            raise ExternalServiceError(
                "Embedding 服务未配置，无法执行向量检索",
                code="EMBEDDING_NOT_CONFIGURED",
            )
        client = self._ensure()
        out: list[list[float]] = []
        batch = max(settings.embedding_batch_size, 1)
        for i in range(0, len(texts), batch):
            chunk = texts[i:i + batch]
            resp = await client.post(
                "/embeddings",
                json={"model": settings.embedding_model, "input": chunk},
            )
            resp.raise_for_status()
            data = resp.json()["data"]
            if len(data) != len(chunk):
                raise ExternalServiceError("Embedding 返回数量与输入不一致", code="EMBEDDING_ERROR")
            out.extend([item["embedding"] for item in sorted(data, key=lambda d: d["index"])])
        return out

    async def embed_query(self, text: str) -> list[float]:
        return (await self.embed([text]))[0]


def embedding_client() -> EmbeddingClient:
    return EmbeddingClient()
