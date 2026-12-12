"""体征、评估、膳食、事件、通知、文档、聊天等 schema。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, model_validator


# ---------- 体征 ----------
class VitalSignIn(BaseModel):
    measured_at: datetime | None = None  # 缺省为当前时间
    systolic: int | None = Field(default=None, ge=50, le=260)
    diastolic: int | None = Field(default=None, ge=30, le=160)
    heart_rate: int | None = Field(default=None, ge=25, le=250)
    blood_glucose: float | None = Field(default=None, ge=1.0, le=40.0)
    temperature: float | None = Field(default=None, ge=33.0, le=43.0)
    spo2: int | None = Field(default=None, ge=50, le=100)
    source: str = "manual"
    external_ref: str | None = None
    note: str | None = None

    @model_validator(mode="after")
    def check(self) -> "VitalSignIn":
        if self.systolic is None and self.diastolic is None and self.heart_rate is None \
                and self.blood_glucose is None and self.temperature is None and self.spo2 is None:
            raise ValueError("至少提供一项体征指标")
        if self.systolic is not None and self.diastolic is not None and self.systolic <= self.diastolic:
            raise ValueError("收缩压必须大于舒张压")
        return self


class VitalBatchIn(BaseModel):
    items: list[VitalSignIn] = Field(min_length=1, max_length=200)
    trigger_assessment: bool = False


class VitalOut(BaseModel):
    id: str
    elder_id: str
    measured_at: datetime
    systolic: int | None
    diastolic: int | None
    heart_rate: int | None
    blood_glucose: float | None
    temperature: float | None
    spo2: int | None
    source: str
    external_ref: str | None
    note: str | None

    class Config:
        from_attributes = True


# ---------- 健康评估 ----------
class AssessmentCreate(BaseModel):
    elder_id: str
    vital_sign_id: str | None = None  # 缺省取最新体征
    symptoms: str | None = None  # 用户补充症状描述


class AssessmentOut(BaseModel):
    id: str
    elder_id: str
    elder_name: str | None = None
    risk_level: str
    risk_summary: str
    abnormal_metrics: list
    matched_rules: list
    rule_version_id: str | None
    data_missing: list
    suggested_actions: list
    recommend_diet: bool
    create_alert: bool
    need_review: bool
    confidence: float
    llm_narrative: str | None
    input_snapshot: dict
    model_info: dict
    request_id: str
    created_at: datetime

    class Config:
        from_attributes = True


# ---------- 膳食 ----------
class DietPlanCreate(BaseModel):
    elder_id: str
    assessment_id: str | None = None
    days: int = Field(default=1, ge=1, le=7)
    meal_requirements: str | None = None  # 口味/软食等需求


class DietPlanOut(BaseModel):
    id: str
    elder_id: str
    elder_name: str | None = None
    assessment_id: str | None
    plan_days: int
    plan: list
    reference_docs: list
    review_status: str
    needs_nutritionist: bool
    model_info: dict
    request_id: str
    created_at: datetime

    class Config:
        from_attributes = True


# ---------- 高风险事件 ----------
class AlertReviewIn(BaseModel):
    action: str = Field(pattern="^(approve|reject)$")
    comment: str | None = None

    @model_validator(mode="after")
    def check(self) -> "AlertReviewIn":
        if self.action == "reject" and not (self.comment or "").strip():
            raise ValueError("驳回必须填写原因")
        return self


class AlertOut(BaseModel):
    id: str
    alert_no: str
    elder_id: str
    elder_name: str | None = None
    assessment_id: str
    risk_summary: str
    status: str
    assignee_id: str | None
    thread_id: str | None
    created_at: datetime
    reviewed_at: datetime | None
    escalated_at: datetime | None
    closed_at: datetime | None

    class Config:
        from_attributes = True


class NotificationOut(BaseModel):
    id: str
    alert_event_id: str
    contact_name: str
    channel: str
    recipient: str
    status: str
    retry_count: int
    last_error: str | None
    sent_at: datetime | None
    content_snapshot: dict

    class Config:
        from_attributes = True


# ---------- 文档 ----------
class DocumentOut(BaseModel):
    id: str
    title: str
    doc_type: str
    version_no: int
    status: str
    source: str | None
    content_hash: str
    chunk_count: int
    error: str | None
    created_at: datetime

    class Config:
        from_attributes = True


# ---------- 聊天 ----------
class ChatRequest(BaseModel):
    session_id: str | None = None
    message: str = Field(min_length=1, max_length=4000)
    elder_id: str | None = None
    intent: str | None = None  # 显式指定意图（页面选择 Agent 类型时）
    request_id: str | None = None
    resume: dict | None = None  # 人工审批后恢复：{"approved": true, "comment": "..."}
    idempotency_key: str | None = None


class Citation(BaseModel):
    document_id: str
    title: str
    version_no: int
    page_or_section: str | None
    chunk_id: str
    score: float | None = None
    snippet: str | None = None


class ConversationOut(BaseModel):
    id: str
    title: str
    agent_type: str
    status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MessageOut(BaseModel):
    id: str
    seq: int
    role: str
    content: str
    meta: dict

    class Config:
        from_attributes = True


# ---------- 反馈 ----------
class FeedbackIn(BaseModel):
    target_type: str = Field(pattern="^(assessment|diet_plan|qa|alert)$")
    target_id: str
    action: str = Field(pattern="^(adopt|modify|reject)$")
    score: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = None


class FeedbackOut(FeedbackIn):
    id: str
    created_at: datetime

    class Config:
        from_attributes = True


# ---------- 管理 ----------
class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    display_name: str
    password: str = Field(min_length=8, max_length=128)
    role: str
    must_change_password: bool = True


class UserOut(BaseModel):
    id: str
    username: str
    display_name: str
    role: str
    is_active: bool
    must_change_password: bool
    created_at: datetime

    class Config:
        from_attributes = True


class RuleVersionIn(BaseModel):
    version_no: int
    rules: dict
    remark: str | None = None
    activate: bool = False


class RuleVersionOut(BaseModel):
    id: str
    version_no: int
    rules: dict
    status: str
    remark: str | None
    activated_at: datetime | None
    created_at: datetime

    class Config:
        from_attributes = True
