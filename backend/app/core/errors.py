"""统一错误码与 API 异常。"""
from __future__ import annotations

from typing import Any


class ApiError(Exception):
    status_code = 400
    code = "BAD_REQUEST"

    def __init__(self, message: str, *, code: str | None = None,
                 status_code: int | None = None, details: Any = None) -> None:
        self.message = message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code
        self.details = details
        super().__init__(message)


class AuthError(ApiError):
    status_code = 401
    code = "UNAUTHORIZED"


class PermissionDenied(ApiError):
    status_code = 403
    code = "FORBIDDEN"


class NotFound(ApiError):
    status_code = 404
    code = "NOT_FOUND"


class ConflictError(ApiError):
    status_code = 409
    code = "CONFLICT"


class ValidationError(ApiError):
    status_code = 422
    code = "VALIDATION_ERROR"


class RateLimitError(ApiError):
    status_code = 429
    code = "RATE_LIMITED"


class ExternalServiceError(ApiError):
    status_code = 503
    code = "EXTERNAL_SERVICE_UNAVAILABLE"

    def __init__(self, message: str, *, code: str | None = None, details: Any = None) -> None:
        super().__init__(message, code=code, details=details)


# 业务错误码（响应体中返回，便于前端定位）
ERROR_CODES = {
    "LLM_NOT_CONFIGURED": "LLM 服务未配置",
    "LLM_TIMEOUT": "LLM 请求超时",
    "LLM_INVALID_OUTPUT": "LLM 输出校验失败",
    "EMBEDDING_NOT_CONFIGURED": "Embedding 服务未配置",
    "RAG_NO_EVIDENCE": "知识库中未找到可靠依据",
    "DietConstraintViolation": "膳食建议包含禁忌内容",
    "SMS_CHANNEL_UNCONFIGURED": "短信通道未配置",
    "SMTP_UNCONFIGURED": "邮件通道未配置",
    "WEBHOOK_UNCONFIGURED": "Webhook 通道未配置",
    "ILLEGAL_STATE_TRANSITION": "非法状态迁移",
    "DUPLICATE_REQUEST": "重复请求",
}
