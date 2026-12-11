"""统一响应结构、分页、错误码。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    code: str = "OK"
    message: str = "success"
    data: T | None = None
    request_id: str | None = None


class PageMeta(BaseModel):
    page: int
    page_size: int
    total: int


class PageData(BaseModel, Generic[T]):
    items: list[T]
    meta: PageMeta


def error_body(code: str, message: str, details: Any = None, request_id: str | None = None) -> dict:
    return {"code": code, "message": message, "data": None, "details": details, "request_id": request_id}
