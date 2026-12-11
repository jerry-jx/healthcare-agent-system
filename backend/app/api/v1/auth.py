"""Auth API：登录、刷新、登出、当前用户、修改密码。"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import CurrentUser, get_db
from app.core.errors import AuthError
from app.core.rate_limit import check_rate_limit
from app.core.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models import RefreshToken, User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    MeResponse,
    RefreshRequest,
    TokenResponse,
)
from app.services.audit_service import write_audit

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    settings = get_settings()
    check_rate_limit(f"login:{_client_ip(request)}", settings.rate_limit_login_per_minute)
    user = db.scalar(select(User).where(User.username == body.username))
    if user is None or not verify_password(body.password, user.password_hash):
        write_audit(
            db, org_id=None, user_id=None, action="login_failed",
            resource_type="user", detail={"username": body.username},
            ip=_client_ip(request),
        )
        raise AuthError("用户名或密码错误")
    if not user.is_active:
        raise AuthError("账号已停用")

    access, _ = create_access_token(user.id, user.org_id, user.role)
    refresh_token, jti = create_refresh_token(user.id)
    db.add(RefreshToken(
        user_id=user.id,
        jti=jti,
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days),
    ))
    user.last_login_at = datetime.now(UTC)
    write_audit(
        db, org_id=user.org_id, user_id=user.id, action="login",
        resource_type="user", resource_id=user.id, ip=_client_ip(request),
    )
    return TokenResponse(access_token=access, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
def refresh(body: RefreshRequest, db: Session = Depends(get_db)) -> TokenResponse:
    try:
        payload = decode_token(body.refresh_token, "refresh")
    except TokenError as exc:
        raise AuthError(str(exc)) from exc
    jti = str(payload.get("jti", ""))
    record = db.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
    if record is None or record.revoked:
        raise AuthError("刷新令牌已失效，请重新登录")
    user = db.get(User, str(payload["sub"]))
    if user is None or not user.is_active:
        raise AuthError("用户不存在或已停用")
    access, _ = create_access_token(user.id, user.org_id, user.role)
    new_refresh, new_jti = create_refresh_token(user.id)
    # 刷新令牌旋转：旧 refresh 作废
    record.revoked = True
    db.add(RefreshToken(
        user_id=user.id,
        jti=new_jti,
        expires_at=datetime.now(UTC) + timedelta(days=get_settings().refresh_token_expire_days),
    ))
    return TokenResponse(access_token=access, refresh_token=new_refresh)


@router.post("/logout")
def logout(body: RefreshRequest, user: CurrentUser, db: Session = Depends(get_db)) -> dict:
    try:
        payload = decode_token(body.refresh_token, "refresh")
        record = db.scalar(select(RefreshToken).where(RefreshToken.jti == str(payload.get("jti", ""))))
        if record is not None:
            record.revoked = True
    except TokenError:
        pass  # 无效令牌视为已登出
    write_audit(db, org_id=user.org_id, user_id=user.id, action="logout", resource_type="user")
    return {"code": "OK", "message": "已退出登录"}


@router.get("/me", response_model=MeResponse)
def me(user: CurrentUser) -> MeResponse:
    return MeResponse(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        org_id=user.org_id,
        must_change_password=user.must_change_password,
    )


@router.post("/change-password")
def change_password(
    body: ChangePasswordRequest, user: CurrentUser, db: Session = Depends(get_db)
) -> dict:
    if not verify_password(body.old_password, user.password_hash):
        raise AuthError("原密码错误")
    if body.old_password == body.new_password:
        raise AuthError("新密码不能与原密码相同")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    # 全端下线
    for token in db.scalars(
        select(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked.is_(False))
    ):
        token.revoked = True
    write_audit(db, org_id=user.org_id, user_id=user.id, action="change_password", resource_type="user")
    return {"code": "OK", "message": "密码已修改，请重新登录"}
