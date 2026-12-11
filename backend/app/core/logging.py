"""JSON 结构化日志：不记录密码、令牌与完整健康隐私。"""
from __future__ import annotations

import logging
import sys
from typing import Any

from app.core.config import get_settings

REDACT_KEYS = {"password", "token", "api_key", "secret", "authorization", "refresh_token"}

# 敏感正文（健康提示词等）按配置脱敏时的替换标记
MASK = "***MASKED***"


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        import orjson

        payload: dict[str, Any] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        ctx = getattr(record, "ctx", None)
        if isinstance(ctx, dict):
            for key, value in ctx.items():
                if key.lower() in REDACT_KEYS:
                    payload[key] = MASK
                else:
                    payload[key] = value
        if record.exc_info and record.exc_info[0] is not None:
            payload["exception"] = self.formatException(record.exc_info)
        try:
            return orjson.dumps(payload).decode("utf-8")
        except (TypeError, ValueError):
            import json

            return json.dumps(payload, ensure_ascii=False, default=str)


class CtxLogger:
    """轻量日志包装：log.info(msg, extra={"ctx": {...}}) 合并上下文。"""

    def __init__(self, name: str, context: dict[str, Any]) -> None:
        self._logger = logging.getLogger(name)
        self._context = context

    def _emit(self, level: int, msg: str, extra: dict[str, Any] | None = None) -> None:
        ctx: dict[str, Any] = dict(self._context)
        if extra and isinstance(extra.get("ctx"), dict):
            ctx.update(extra["ctx"])
        self._logger.log(level, msg, extra={"ctx": ctx})

    def info(self, msg: str, extra: dict[str, Any] | None = None) -> None:
        self._emit(logging.INFO, msg, extra)

    def warning(self, msg: str, extra: dict[str, Any] | None = None) -> None:
        self._emit(logging.WARNING, msg, extra)

    def error(self, msg: str, extra: dict[str, Any] | None = None) -> None:
        self._emit(logging.ERROR, msg, extra)

    def exception(self, msg: str, extra: dict[str, Any] | None = None) -> None:
        self._logger.exception(msg, extra={"ctx": {**self._context, **((extra or {}).get("ctx", {}) if extra else {})}})


def setup_logging() -> None:
    settings = get_settings()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(settings.log_level)
    for noisy in ("uvicorn.access", "httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str, **context: Any) -> CtxLogger:
    return CtxLogger(name, context)


def mask_sensitive(text: str | None, enabled: bool | None = None) -> str | None:
    """审计日志中对敏感正文的可配置脱敏。"""
    if text is None:
        return None
    if enabled is None:
        enabled = get_settings().audit_mask_sensitive
    if not enabled:
        return text
    if len(text) <= 12:
        return MASK
    return text[:6] + MASK + text[-4:]
