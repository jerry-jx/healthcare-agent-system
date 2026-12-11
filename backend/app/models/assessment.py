"""风险评估、健康评估、膳食计划模型。"""
from __future__ import annotations

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UuidPkMixin, VersionMixin

RISK_LEVELS = ("LOW", "MEDIUM", "HIGH")
RULE_STATUS = ("draft", "active", "deprecated")


class RiskRuleVersion(Base, UuidPkMixin, TimestampMixin):
    __tablename__ = "risk_rule_versions"
    __table_args__ = (UniqueConstraint("org_id", "version_no", name="uq_rulever_org_no"),)

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    version_no: Mapped[int] = mapped_column(nullable=False)
    rules: Mapped[dict] = mapped_column(JSON, nullable=False)  # 结构化规则配置
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)  # 必须声明"非临床标准"
    created_by: Mapped[str | None] = mapped_column(String(32), nullable=True)
    activated_at: Mapped[object | None] = mapped_column(DateTime(timezone=True), nullable=True)


class HealthAssessment(Base, UuidPkMixin, TimestampMixin):
    __tablename__ = "health_assessments"
    __table_args__ = (
        UniqueConstraint("org_id", "request_id", name="uq_assess_org_request"),
        Index("ix_assess_org_elder_time", "org_id", "elder_id", "created_at"),
    )

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    elder_id: Mapped[str] = mapped_column(String(32), ForeignKey("elders.id"), nullable=False)
    vital_sign_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    risk_level: Mapped[str] = mapped_column(String(10), nullable=False)  # LOW|MEDIUM|HIGH
    risk_summary: Mapped[str] = mapped_column(Text, nullable=False)
    abnormal_metrics: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    matched_rules: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    rule_version_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    data_missing: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    suggested_actions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    recommend_diet: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    create_alert: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    need_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confidence: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False)
    llm_narrative: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    model_info: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(32), nullable=True)


class DietPlan(Base, UuidPkMixin, TimestampMixin, VersionMixin):
    __tablename__ = "diet_plans"
    __table_args__ = (
        UniqueConstraint("org_id", "request_id", name="uq_diet_org_request"),
        Index("ix_diet_org_elder", "org_id", "elder_id"),
    )

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    elder_id: Mapped[str] = mapped_column(String(32), ForeignKey("elders.id"), nullable=False)
    assessment_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    plan_days: Mapped[int] = mapped_column(default=1, nullable=False)
    plan: Mapped[list] = mapped_column(JSON, nullable=False)  # [{day, meals:[...]}]
    reference_docs: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    constraints_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    review_status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    needs_nutritionist: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    model_info: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(32), nullable=True)


class DietPlanItem(Base, UuidPkMixin):
    __tablename__ = "diet_plan_items"
    __table_args__ = (Index("ix_diet_items_plan", "diet_plan_id"),)

    diet_plan_id: Mapped[str] = mapped_column(String(32), ForeignKey("diet_plans.id"), nullable=False)
    day: Mapped[int] = mapped_column(default=1, nullable=False)
    meal_type: Mapped[str] = mapped_column(String(20), nullable=False)  # breakfast|lunch|dinner|snack
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    ingredients: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    portion: Mapped[str | None] = mapped_column(String(120), nullable=True)
    substitutes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    nutrition_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    warnings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
