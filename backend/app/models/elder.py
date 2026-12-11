"""老人档案、家属联系人/绑定、体征模型。"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UuidPkMixin, VersionMixin

ELDER_STATUS = ("active", "discharged", "deceased")


class Elder(Base, UuidPkMixin, TimestampMixin, VersionMixin):
    __tablename__ = "elders"
    __table_args__ = (
        UniqueConstraint("org_id", "elder_no", name="uq_elders_org_no"),
        Index("ix_elders_org_status", "org_id", "status"),
    )

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    elder_no: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    gender: Mapped[str] = mapped_column(String(10), nullable=False)  # male | female | other
    birth_date: Mapped[date] = mapped_column(Date, nullable=False)
    room_no: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 健康信息（JSON 数组存储）
    medical_history: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    chronic_conditions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    allergies: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    dietary_restrictions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    swallowing_risk: Mapped[str] = mapped_column(String(10), default="none", nullable=False)
    special_care_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 隐私与家属可见摘要分离
    public_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    latest_risk_level: Mapped[str | None] = mapped_column(String(10), nullable=True)

    # 软删除
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(32), nullable=True)
    updated_by: Mapped[str | None] = mapped_column(String(32), nullable=True)

    family_contacts: Mapped[list["FamilyContact"]] = relationship(
        "FamilyContact",
        primaryjoin="FamilyContact.elder_id == Elder.id",
        foreign_keys="FamilyContact.elder_id",
        lazy="selectin",
    )


class FamilyContact(Base, UuidPkMixin, TimestampMixin):
    __tablename__ = "family_contacts"
    __table_args__ = (Index("ix_family_contacts_elder", "elder_id"),)

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    elder_id: Mapped[str] = mapped_column(String(32), ForeignKey("elders.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    relation: Mapped[str] = mapped_column(String(30), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    channels: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # ["email","webhook","sms"]
    webhook_url: Mapped[str | None] = mapped_column(String(500), nullable=True)


class ElderFamilyBinding(Base, UuidPkMixin, TimestampMixin):
    __tablename__ = "elder_family_bindings"
    __table_args__ = (UniqueConstraint("elder_id", "user_id", name="uq_binding_elder_user"),)

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    elder_id: Mapped[str] = mapped_column(String(32), ForeignKey("elders.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id"), nullable=False)
    scope: Mapped[str] = mapped_column(String(20), default="summary", nullable=False)  # summary | full
    created_by: Mapped[str | None] = mapped_column(String(32), nullable=True)


class VitalSign(Base, UuidPkMixin, TimestampMixin):
    __tablename__ = "vital_signs"
    __table_args__ = (
        UniqueConstraint("org_id", "elder_id", "external_ref", name="uq_vitals_external_ref"),
        Index("ix_vitals_org_elder_time", "org_id", "elder_id", "measured_at"),
    )

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    elder_id: Mapped[str] = mapped_column(String(32), ForeignKey("elders.id"), nullable=False)
    measured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    systolic: Mapped[int | None] = mapped_column(nullable=True)   # mmHg
    diastolic: Mapped[int | None] = mapped_column(nullable=True)  # mmHg
    heart_rate: Mapped[int | None] = mapped_column(nullable=True)  # bpm
    blood_glucose: Mapped[float | None] = mapped_column(nullable=True)  # mmol/L
    temperature: Mapped[float | None] = mapped_column(nullable=True)  # °C
    spo2: Mapped[int | None] = mapped_column(nullable=True)  # %
    source: Mapped[str] = mapped_column(String(20), default="manual", nullable=False)
    recorded_by: Mapped[str | None] = mapped_column(String(32), nullable=True)
    external_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
