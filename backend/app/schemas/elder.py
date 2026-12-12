"""老人档案与家属联系人 schema。"""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field, model_validator


class FamilyContactIn(BaseModel):
    name: str
    relation: str
    phone: str | None = None
    email: str | None = None
    priority: int = 1
    enabled: bool = True
    channels: list[str] = Field(default_factory=list)  # email/webhook/sms
    webhook_url: str | None = None

    @model_validator(mode="after")
    def check_channels(self) -> "FamilyContactIn":
        for ch in self.channels:
            if ch not in ("email", "webhook", "sms"):
                raise ValueError(f"不支持的通知渠道: {ch}")
        if "email" in self.channels and not self.email:
            raise ValueError("启用 email 渠道必须提供邮箱")
        if "webhook" in self.channels and not self.webhook_url:
            raise ValueError("启用 webhook 渠道必须提供 URL")
        if "sms" in self.channels and not self.phone:
            raise ValueError("启用 sms 渠道必须提供手机号")
        return self


class ElderCreate(BaseModel):
    elder_no: str = Field(max_length=40)
    name: str = Field(max_length=80)
    gender: str = Field(pattern="^(male|female|other)$")
    birth_date: date
    room_no: str | None = None
    status: str = "active"
    notes: str | None = None
    medical_history: list[str] = Field(default_factory=list)
    chronic_conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    dietary_restrictions: list[str] = Field(default_factory=list)
    swallowing_risk: str = Field(default="none", pattern="^(none|low|high)$")
    special_care_notes: str | None = None
    public_summary: str | None = None
    family_contacts: list[FamilyContactIn] = Field(default_factory=list)


class ElderUpdate(BaseModel):
    name: str | None = None
    gender: str | None = None
    birth_date: date | None = None
    room_no: str | None = None
    status: str | None = None
    notes: str | None = None
    medical_history: list[str] | None = None
    chronic_conditions: list[str] | None = None
    allergies: list[str] | None = None
    dietary_restrictions: list[str] | None = None
    swallowing_risk: str | None = None
    special_care_notes: str | None = None
    public_summary: str | None = None
    # 乐观锁：客户端带上当前版本号
    expected_version: int | None = None


class FamilyContactOut(FamilyContactIn):
    id: str
    elder_id: str

    class Config:
        from_attributes = True


class ElderOut(BaseModel):
    id: str
    org_id: str
    elder_no: str
    name: str
    gender: str
    birth_date: date
    room_no: str | None
    status: str
    notes: str | None
    medical_history: list[str]
    chronic_conditions: list[str]
    allergies: list[str]
    dietary_restrictions: list[str]
    swallowing_risk: str
    special_care_notes: str | None
    public_summary: str | None
    latest_risk_level: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    family_contacts: list[FamilyContactOut] = Field(default_factory=list)

    class Config:
        from_attributes = True


class ElderFamilySummary(BaseModel):
    """家属可见的授权摘要：不含完整病史/护理隐私。"""

    id: str
    name: str
    gender: str
    age_years: int | None = None
    room_no: str | None
    status: str
    public_summary: str | None
    latest_risk_level: str | None


class BindingIn(BaseModel):
    elder_id: str
    user_id: str
    scope: str = "summary"
