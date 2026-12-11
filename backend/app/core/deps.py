"""FastAPI 依赖：认证上下文、角色与机构隔离校验。

org_id 永远从 JWT 获取，绝不信任请求参数（需求第三节）。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AuthError, PermissionDenied
from app.core.security import TokenError, decode_token
from app.db.session import get_db
from app.models import User

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user_id: str
    org_id: str
    role: str
    token: str
    request_id: str | None = None


def get_auth(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> AuthContext:
    if credentials is None or not credentials.credentials:
        raise AuthError("缺少认证令牌")
    try:
        payload = decode_token(credentials.credentials, "access")
    except TokenError as exc:
        raise AuthError(str(exc)) from exc
    return AuthContext(
        user_id=str(payload.get("sub", "")),
        org_id=str(payload.get("org_id", "")),
        role=str(payload.get("role", "")),
        token=credentials.credentials,
    )


def get_current_user(
    auth: Annotated[AuthContext, Depends(get_auth)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    user = session_get_user(db, auth.user_id)
    if user is None:
        raise AuthError("用户不存在")
    if not user.is_active:
        raise AuthError("用户已停用")
    if user.org_id != auth.org_id:
        raise AuthError("令牌与用户机构不匹配")
    return user


def session_get_user(db: Session, user_id: str) -> User | None:
    return db.scalar(select(User).where(User.id == user_id))


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: str):
    """角色校验依赖工厂。"""

    def dependency(user: CurrentUser) -> User:
        if user.role not in roles:
            raise PermissionDenied(f"当前角色 {user.role} 无权执行该操作")
        return user

    return dependency


def require_staff(user: CurrentUser) -> User:
    """非家属的机构工作人员（评估/录入等操作）。"""
    if user.role == "FAMILY":
        raise PermissionDenied("家属角色无权执行该操作")
    return user


def require_admin(user: CurrentUser) -> User:
    if user.role not in ("ORG_ADMIN", "PLATFORM_ADMIN"):
        raise PermissionDenied("仅管理员可执行该操作")
    return user


def get_request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)
