"""体征服务：录入校验、批量幂等导入、历史查询。"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.models import Elder, VitalSign
from app.schemas.business import VitalSignIn
from app.services.elder_service import get_elder_checked


def _validate_unit_ranges(data: VitalSignIn) -> None:
    """单位与合理范围校验（schema 已做粗校验，这里兜底）。"""
    if data.temperature is not None and not (33.0 <= data.temperature <= 43.0):
        raise ValueError("体温超出合理范围（33-43°C）")
    if data.blood_glucose is not None and not (1.0 <= data.blood_glucose <= 40.0):
        raise ValueError("血糖超出合理范围（1-40 mmol/L）")
    if data.measured_at is not None:
        now = datetime.now(UTC)
        if data.measured_at > now:
            raise ValueError("测量时间不能晚于当前时间")


def create_vital(
    session: Session,
    user,
    elder_id: str,
    data: VitalSignIn,
    *,
    source: str = "manual",
) -> tuple[VitalSign, bool]:
    """返回 (记录, 是否幂等跳过)。相同 external_ref 幂等，不产生重复记录。"""
    _validate_unit_ranges(data)
    elder = get_elder_checked(session, user, elder_id)
    if data.external_ref:
        existing = session.scalar(
            select(VitalSign).where(
                VitalSign.org_id == user.org_id,
                VitalSign.elder_id == elder.id,
                VitalSign.external_ref == data.external_ref,
            )
        )
        if existing is not None:
            return existing, True
    vital = VitalSign(
        org_id=user.org_id,
        elder_id=elder.id,
        measured_at=data.measured_at or datetime.now(UTC),
        systolic=data.systolic,
        diastolic=data.diastolic,
        heart_rate=data.heart_rate,
        blood_glucose=data.blood_glucose,
        temperature=data.temperature,
        spo2=data.spo2,
        source=source,
        recorded_by=user.id,
        external_ref=data.external_ref,
        note=data.note,
    )
    session.add(vital)
    session.flush()
    return vital, False


def batch_import(
    session: Session,
    user,
    elder_id: str,
    items: list[VitalSignIn],
    *,
    source: str = "api",
) -> dict:
    created, skipped, errors = 0, 0, []
    for idx, item in enumerate(items):
        try:
            _, was_dup = create_vital(session, user, elder_id, item, source=source)
            if was_dup:
                skipped += 1
            else:
                created += 1
        except (ValueError, NotFound) as exc:
            errors.append({"index": idx, "error": str(exc)})
    session.flush()
    return {"created": created, "skipped": skipped, "errors": errors}


def latest_vitals(session: Session, org_id: str, elder_id: str, limit: int = 20) -> list[VitalSign]:
    return list(session.scalars(
        select(VitalSign)
        .where(VitalSign.org_id == org_id, VitalSign.elder_id == elder_id)
        .order_by(VitalSign.measured_at.desc())
        .limit(limit)
    ))


def get_vital_checked(session: Session, user, vital_id: str) -> VitalSign:
    vital = session.get(VitalSign, vital_id)
    if vital is None or vital.org_id != user.org_id:
        raise NotFound("体征记录不存在")
    return vital


def vitals_to_dict(vitals: list[VitalSign]) -> dict[str, float | int | None]:
    """取最新一条有效体征转为规则引擎输入。"""
    if not vitals:
        return {}
    v = vitals[0]  # 已按 measured_at desc 排序
    return {
        "systolic": v.systolic,
        "diastolic": v.diastolic,
        "heart_rate": v.heart_rate,
        "blood_glucose": v.blood_glucose,
        "temperature": v.temperature,
        "spo2": v.spo2,
    }


def elder_exists(session: Session, org_id: str, elder_id: str) -> Elder:
    elder = session.get(Elder, elder_id)
    if elder is None or elder.org_id != org_id or elder.deleted_at is not None:
        raise NotFound("老人档案不存在")
    return elder
