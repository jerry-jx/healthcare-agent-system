"""幂等键服务：request_id 预留与复用，防重复创建评估/事件/通知。"""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_session_factory
from app.models import IdempotencyKey


def reserve_request_id(org_id: str, scope: str, biz_key: str | None = None) -> str:
    """生成 request_id。提供 biz_key 时幂等复用：相同业务键返回相同 request_id。"""
    session = get_session_factory()()
    try:
        if biz_key:
            idem = f"{scope}:{biz_key}"
            existing = session.scalar(
                select(IdempotencyKey).where(
                    IdempotencyKey.org_id == org_id,
                    IdempotencyKey.scope == scope,
                    IdempotencyKey.idem_key == idem,
                )
            )
            if existing is not None:
                stored = existing.result_snapshot.get("request_id")
                if stored:
                    return str(stored)
            request_id = uuid4().hex
            session.add(IdempotencyKey(
                org_id=org_id,
                scope=scope,
                idem_key=idem,
                result_snapshot={"request_id": request_id},
            ))
            session.commit()
            return request_id
        return uuid4().hex
    finally:
        session.close()


def store_result(org_id: str, scope: str, biz_key: str, snapshot: dict) -> None:
    session = get_session_factory()()
    try:
        idem = f"{scope}:{biz_key}"
        existing = session.scalar(
            select(IdempotencyKey).where(
                IdempotencyKey.org_id == org_id,
                IdempotencyKey.scope == scope,
                IdempotencyKey.idem_key == idem,
            )
        )
        if existing is not None:
            existing.result_snapshot = snapshot
        else:
            session.add(IdempotencyKey(
                org_id=org_id, scope=scope, idem_key=idem, result_snapshot=snapshot,
            ))
        session.commit()
    finally:
        session.close()
