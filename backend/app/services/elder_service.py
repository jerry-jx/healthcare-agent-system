"""老人档案服务：CRUD、筛选、软删除、冲突检测、家属摘要。"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import ConflictError, NotFound, PermissionDenied, ValidationError
from app.models import Elder, ElderFamilyBinding, FamilyContact, User
from app.schemas.elder import ElderCreate, ElderUpdate, FamilyContactIn


def _visible_elder_scope(session: Session, user: User):
    """按角色构造可见老人范围（FAMILY 只能看绑定的老人）。"""
    stmt = select(Elder).where(Elder.org_id == user.org_id, Elder.deleted_at.is_(None))
    if user.role == "FAMILY":
        bound = select(ElderFamilyBinding.elder_id).where(
            ElderFamilyBinding.user_id == user.id,
            ElderFamilyBinding.org_id == user.org_id,
        )
        stmt = stmt.where(Elder.id.in_(bound))
    return stmt


def get_elder_checked(session: Session, user: User, elder_id: str, *, full: bool = True) -> Elder:
    """机构隔离 + 家属绑定校验。404 与跨机构访问不泄露存在性。"""
    elder = session.scalar(
        select(Elder)
        .where(Elder.id == elder_id, Elder.org_id == user.org_id, Elder.deleted_at.is_(None))
        .options(selectinload(Elder.family_contacts))
    )
    if elder is None:
        raise NotFound("老人档案不存在")
    if user.role == "FAMILY":
        binding = session.scalar(
            select(ElderFamilyBinding).where(
                ElderFamilyBinding.elder_id == elder_id,
                ElderFamilyBinding.user_id == user.id,
            )
        )
        if binding is None:
            raise PermissionDenied("未绑定该老人，家属无法访问")
        if full and binding.scope != "full":
            raise PermissionDenied("家属仅有授权摘要访问权限")
    return elder


def list_elders(
    session: Session,
    user: User,
    *,
    keyword: str | None = None,
    risk_level: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Elder], int]:
    stmt = _visible_elder_scope(session, user)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(or_(Elder.name.like(like), Elder.elder_no.like(like)))
    if risk_level:
        stmt = stmt.where(Elder.latest_risk_level == risk_level)
    if status:
        stmt = stmt.where(Elder.status == status)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    stmt = stmt.order_by(Elder.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    return list(session.scalars(stmt)), total


def create_elder(session: Session, user: User, data: ElderCreate) -> Elder:
    dup = session.scalar(
        select(Elder).where(
            Elder.org_id == user.org_id,
            Elder.elder_no == data.elder_no,
            Elder.deleted_at.is_(None),
        )
    )
    if dup is not None:
        raise ConflictError(f"老人编号 {data.elder_no} 已存在")
    elder = Elder(
        org_id=user.org_id,
        created_by=user.id,
        updated_by=user.id,
        **{k: v for k, v in data.model_dump().items() if k != "family_contacts"},
    )
    session.add(elder)
    session.flush()
    for contact in data.family_contacts:
        session.add(_contact_model(elder, contact))
    session.flush()
    return elder


def _contact_model(elder: Elder, contact: FamilyContactIn) -> FamilyContact:
    return FamilyContact(
        org_id=elder.org_id,
        elder_id=elder.id,
        **contact.model_dump(),
    )


def update_elder(session: Session, user: User, elder_id: str, data: ElderUpdate) -> Elder:
    elder = get_elder_checked(session, user, elder_id)
    if data.expected_version is not None and data.expected_version != elder.version:
        raise ConflictError(
            f"档案已被他人修改（当前版本 {elder.version}，提交版本 {data.expected_version}），请刷新后重试"
        )
    changed = False
    for field, value in data.model_dump(exclude={"expected_version"}, exclude_none=True).items():
        if getattr(elder, field) != value:
            setattr(elder, field, value)
            changed = True
    if changed:
        elder.version += 1
        elder.updated_by = user.id
    session.flush()
    return elder


def soft_delete_elder(session: Session, user: User, elder_id: str) -> Elder:
    elder = get_elder_checked(session, user, elder_id)
    if user.role not in ("ORG_ADMIN", "PLATFORM_ADMIN"):
        raise PermissionDenied("仅机构管理员可删除档案")
    elder.deleted_at = datetime.now(UTC)
    elder.updated_by = user.id
    session.flush()
    return elder


def add_contact(session: Session, user: User, elder_id: str, contact: FamilyContactIn) -> FamilyContact:
    elder = get_elder_checked(session, user, elder_id)
    model = _contact_model(elder, contact)
    session.add(model)
    session.flush()
    return model


def family_summaries(session: Session, user: User) -> list[dict]:
    """家属可见的授权摘要列表。"""
    bindings = list(session.scalars(
        select(ElderFamilyBinding).where(ElderFamilyBinding.user_id == user.id)
    ))
    summaries = []
    for b in bindings:
        elder = session.get(Elder, b.elder_id)
        if elder is None or elder.deleted_at is not None or elder.org_id != user.org_id:
            continue
        age = None
        if elder.birth_date:
            today = datetime.now(UTC).date()
            age = today.year - elder.birth_date.year - (
                (today.month, today.day) < (elder.birth_date.month, elder.birth_date.day)
            )
        summaries.append({
            "id": elder.id,
            "name": elder.name,
            "gender": elder.gender,
            "age_years": age,
            "room_no": elder.room_no,
            "status": elder.status,
            "public_summary": elder.public_summary,
            "latest_risk_level": elder.latest_risk_level,
        })
    return summaries


def validate_gender(gender: str) -> None:
    if gender not in ("male", "female", "other"):
        raise ValidationError("性别取值非法")
