"""应用配置：全部密钥与外部服务地址仅从环境变量读取。"""
from __future__ import annotations

import json
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_json_list(value: str) -> list[str]:
    try:
        parsed = json.loads(value)
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
    except (json.JSONDecodeError, TypeError):
        pass
    return [item.strip() for item in value.split(",") if item.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )

    # ---- 应用 ----
    app_name: str = "康养智能体系统"
    environment: str = "development"  # development | production
    api_prefix: str = "/api/v1"
    secret_key: str = "dev-only-secret-change-me"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 14
    cors_origins: str = "http://localhost:5173,http://localhost:3000"
    max_request_body_bytes: int = 10 * 1024 * 1024  # 10MB
    upload_max_bytes: int = 8 * 1024 * 1024
    upload_allowed_extensions: str = "pdf,docx,txt,md"

    # ---- 数据库 / 缓存 ----
    database_url: str = "sqlite:///./data/healthcare.db"
    redis_url: str = "redis://localhost:6379/0"

    # ---- LLM（OpenAI-compatible，不绑定厂商）----
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: int = 60
    llm_max_retries: int = 2  # 瞬时错误有限退避重试

    # ---- Embedding / Reranker ----
    embedding_api_key: str = ""
    embedding_base_url: str = ""
    embedding_model: str = ""
    embedding_dim: int = 1024
    embedding_batch_size: int = 16
    reranker_enabled: bool = False
    reranker_api_key: str = ""
    reranker_base_url: str = ""
    reranker_model: str = ""

    # ---- RAG ----
    rag_top_k: int = 5
    rag_similarity_threshold: float = 0.35
    rag_candidate_multiplier: int = 3  # 混合召回候选数 = top_k * multiplier
    rag_chunk_size: int = 600
    rag_chunk_overlap: int = 80

    # ---- 通知 ----
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_ssl: bool = True
    webhook_timeout_seconds: int = 10
    notification_max_retries: int = 5
    notification_backoff_base_seconds: int = 5

    # ---- 任务队列 ----
    task_broker: str = "outbox"  # outbox(本地/默认) | celery(生产, 需 Redis)
    celery_worker_concurrency: int = 4
    alert_escalation_timeout_minutes: int = 30

    # ---- 安全 ----
    rate_limit_login_per_minute: int = 10
    rate_limit_sensitive_per_minute: int = 60
    audit_mask_sensitive: bool = True
    require_password_change_in_production: bool = True

    # ---- 可观测性 ----
    log_level: str = "INFO"
    enable_metrics: bool = True
    metrics_token: str = ""  # 为空则仅允许管理员角色访问 /metrics
    langsmith_tracing: bool = False
    langsmith_api_key: str = ""
    langsmith_project: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return _parse_json_list(self.cors_origins)

    @property
    def upload_ext_list(self) -> list[str]:
        return [e.lower().strip(".") for e in self.upload_allowed_extensions.split(",") if e.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key and self.llm_base_url)

    @property
    def embedding_configured(self) -> bool:
        return bool(self.embedding_api_key and self.embedding_base_url and self.embedding_model)

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)


@lru_cache
def get_settings() -> Settings:
    return Settings()
