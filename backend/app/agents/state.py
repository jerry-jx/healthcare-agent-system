"""LangGraph 主状态定义（需求 5.2 字段）。"""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class AgentState(TypedDict, total=False):
    # 请求与身份
    request_id: str
    org_id: str
    user_id: str
    session_id: str
    message: str

    # 业务上下文
    elder_id: str | None
    vital_sign_ids: list[str]
    intent: str  # health_assessment|diet_recommendation|policy_qa|notification|unknown

    # 节点产出
    elder_profile: dict[str, Any] | None
    risk_assessment: dict[str, Any] | None
    diet_plan: dict[str, Any] | None
    alert_event: dict[str, Any] | None
    notification_tasks: list[dict[str, Any]]
    policy_question: str | None
    retrieved_chunks: list[dict[str, Any]]
    answer: str | None
    citations: list[dict[str, Any]]

    # 人工审批
    requires_human: bool
    approval_status: str | None  # approved|rejected|pending

    # 运行控制
    current_node: str
    errors: Annotated[list[str], operator.add]
    retry_count: int
    created_at: str
    updated_at: str
    finished: bool
