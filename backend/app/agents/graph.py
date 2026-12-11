"""主编排图：validate_request → load_context → intent_router → 分支 → END。

- 真正的 StateGraph + 条件边 + Sqlite/Postgres checkpointer + interrupt 人工节点。
- 意图分支：health_assessment / diet_recommendation / policy_qa / notification / unknown。
- 高风险路径：create_alert → human_review(interrupt) → notification_or_close → END。
"""
from __future__ import annotations

import os
from datetime import UTC, datetime
from functools import lru_cache

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from app.agents.nodes.alert import create_alert, human_review_interrupt, notification_or_close
from app.agents.nodes.common import intent_router_node, load_context, validate_request
from app.agents.nodes.diet import run_diet_recommendation
from app.agents.nodes.health import run_health_assessment
from app.agents.nodes.qa import run_policy_qa
from app.agents.state import AgentState
from app.core.config import get_settings


async def clarify(state: AgentState) -> dict:
    """意图不明时提出最少必要的澄清问题，不随意执行其他 Agent。"""
    return {
        "current_node": "clarify",
        "finished": True,
        "answer": (
            "我不确定您的需求，请补充说明，例如：\n"
            "1. 健康评估：\"评估老人张三的健康风险\"（需已录入体征）\n"
            "2. 膳食建议：\"为老人张三生成一周膳食建议\"\n"
            "3. 政策问答：\"入住康养机构的补贴政策是什么\"\n"
            "4. 事件跟进：\"跟进高风险事件审批\""
        ),
    }


async def load_pending_alert(state: AgentState) -> dict:
    """notification 意图：加载该机构最新待复核事件进入审批流。"""
    from sqlalchemy import select

    from app.db.session import async_db_session
    from app.models import AlertEvent

    event_id = (state.get("alert_event") or {}).get("id")
    async with async_db_session() as session:
        if event_id:
            event = session.get(AlertEvent, event_id)
        else:
            event = session.scalar(
                select(AlertEvent)
                .where(
                    AlertEvent.org_id == state["org_id"],
                    AlertEvent.status == "PENDING_REVIEW",
                )
                .order_by(AlertEvent.created_at.desc())
            )
        if event is None:
            return {
                "current_node": "load_alert",
                "finished": True,
                "answer": "当前没有待复核的高风险事件。",
            }
        return {
            "current_node": "load_alert",
            "alert_event": {"id": event.id, "alert_no": event.alert_no, "status": event.status},
            "requires_human": event.status == "PENDING_REVIEW",
        }


def _risk_router(state: AgentState) -> str:
    """评估结果风险路由：HIGH 建事件走审批，其余直接结束。"""
    assessment = state.get("risk_assessment") or {}
    if assessment.get("create_alert") or assessment.get("risk_level") == "HIGH":
        return "create_alert"
    return "assess_done"


def _approval_router(state: AgentState) -> str:
    approval = state.get("approval_status")
    if approval in ("approved", "rejected"):
        return "notification_or_close"
    return "review_end"


def _intent_router(state: AgentState) -> str:
    intent = state.get("intent", "unknown")
    if intent == "health_assessment":
        return "health_assessment"
    if intent == "diet_recommendation":
        return "diet_recommendation"
    if intent == "policy_qa":
        return "policy_qa"
    if intent == "notification":
        return "notification"
    return "clarify"


async def summarize_assessment(state: AgentState) -> dict:
    assessment = state.get("risk_assessment") or {}
    level = assessment.get("risk_level", "LOW")
    lines = [f"风险评估完成：{level}"]
    if assessment.get("abnormal_metrics"):
        lines.append("异常指标：" + "；".join(
            f"{m.get('label')} {m.get('value')}" for m in assessment["abnormal_metrics"]
        ))
    if assessment.get("data_missing"):
        lines.append("建议补测：" + "、".join(assessment["data_missing"]))
    if level == "MEDIUM":
        lines.append("建议按复测计划观察，可继续生成膳食建议；是否通知家属由人工决定。")
    elif level == "LOW":
        lines.append("各项指标正常，保持常规监测。")
    return {"current_node": "summarize", "finished": True, "answer": "\n".join(lines)}


def build_graph(checkpointer: BaseCheckpointSaver | None = None):
    graph = StateGraph(AgentState)
    graph.add_node("validate_request", validate_request)
    graph.add_node("load_context", load_context)
    graph.add_node("intent_router", intent_router_node)
    graph.add_node("health_assessment", run_health_assessment)
    graph.add_node("summarize_assessment", summarize_assessment)
    graph.add_node("create_alert", create_alert)
    graph.add_node("human_review", human_review_interrupt)
    graph.add_node("notification_or_close", notification_or_close)
    graph.add_node("diet_recommendation", run_diet_recommendation)
    graph.add_node("policy_qa", run_policy_qa)
    graph.add_node("notification", load_pending_alert)
    graph.add_node("clarify", clarify)

    graph.add_edge(START, "validate_request")
    graph.add_edge("validate_request", "load_context")
    graph.add_edge("load_context", "intent_router")
    graph.add_conditional_edges("intent_router", _intent_router, {
        "health_assessment": "health_assessment",
        "diet_recommendation": "diet_recommendation",
        "policy_qa": "policy_qa",
        "notification": "notification",
        "clarify": "clarify",
    })
    graph.add_conditional_edges("health_assessment", _risk_router, {
        "create_alert": "create_alert",
        "assess_done": "summarize_assessment",
    })
    graph.add_edge("create_alert", "human_review")
    graph.add_conditional_edges("human_review", _approval_router, {
        "notification_or_close": "notification_or_close",
        "review_end": END,
    })
    graph.add_edge("notification_or_close", END)
    graph.add_edge("summarize_assessment", END)
    graph.add_edge("diet_recommendation", END)
    graph.add_edge("policy_qa", END)
    graph.add_edge("notification", "human_review")
    graph.add_edge("clarify", END)

    return graph.compile(checkpointer=checkpointer)


class GraphRuntime:
    """图运行时：持有编译后的图与 checkpointer 单例。"""

    def __init__(self) -> None:
        self._graph = None
        self._checkpointer: BaseCheckpointSaver | None = None
        self._conn = None

    async def start(self) -> None:
        settings = get_settings()
        checkpoint_db_path = os.environ.get("CHECKPOINT_DB_PATH")
        if checkpoint_db_path:
            import aiosqlite
            from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

            # 检查点必须独立文件，避免与业务库并发写锁冲突
            db_path = checkpoint_db_path
            if not db_path or db_path == ":memory:":
                db_path = "data/checkpoints.db"
            os.makedirs(os.path.dirname(os.path.abspath(db_path)) or ".", exist_ok=True)
            self._conn = await aiosqlite.connect(db_path)
            if not hasattr(self._conn, "is_alive"):
                self._conn.is_alive = lambda: True  # type: ignore[attr-defined]
            self._checkpointer = AsyncSqliteSaver(self._conn)
        elif settings.is_sqlite:
            import aiosqlite
            from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

            db_path = "data/checkpoints.db"
            os.makedirs(os.path.dirname(os.path.abspath(db_path)) or ".", exist_ok=True)
            self._conn = await aiosqlite.connect(db_path)
            if not hasattr(self._conn, "is_alive"):
                self._conn.is_alive = lambda: True  # type: ignore[attr-defined]
            self._checkpointer = AsyncSqliteSaver(self._conn)
        else:
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
            from psycopg_pool import AsyncConnectionPool

            conninfo = settings.database_url
            if conninfo.startswith("postgresql+psycopg://"):
                conninfo = conninfo.replace("postgresql+psycopg://", "postgresql://", 1)
            self._conn = AsyncConnectionPool(conninfo=conninfo, min_size=2, max_size=10, open=False)
            await self._conn.open()
            self._checkpointer = AsyncPostgresSaver(self._conn)
        await self._checkpointer.setup()  # type: ignore[union-attr]
        self._graph = build_graph(self._checkpointer)

    async def stop(self) -> None:
        if self._conn is not None:
            if hasattr(self._conn, "close"):
                await self._conn.close()
            self._conn = None
        self._graph = None
        self._checkpointer = None

    @property
    def graph(self):
        if self._graph is None:
            raise RuntimeError("GraphRuntime 未启动（先调用 start()）")
        return self._graph

    async def run(self, state: dict, thread_id: str) -> dict:
        """执行/恢复图。thread_id = session_id。"""
        config = {"configurable": {"thread_id": thread_id}}
        result = await self.graph.ainvoke(state, config)
        return dict(result) if result else {}

    async def resume(self, thread_id: str, decision: dict) -> dict:
        """人工审批后从检查点恢复。"""
        config = {"configurable": {"thread_id": thread_id}}
        result = await self.graph.ainvoke(Command(resume=decision), config)
        return dict(result) if result else {}

    async def get_state_snapshot(self, thread_id: str) -> dict:
        config = {"configurable": {"thread_id": thread_id}}
        snap = await self.graph.aget_state(config)
        values = snap.values or {}
        return {
            "interrupted": bool(snap.next),
            "next_nodes": list(snap.next),
            "requires_human": values.get("requires_human", False),
            "alert_event": values.get("alert_event"),
            "risk_assessment": values.get("risk_assessment"),
            "answer": values.get("answer"),
        }


_runtime: GraphRuntime | None = None


def graph_runtime() -> GraphRuntime:
    global _runtime
    if _runtime is None:
        _runtime = GraphRuntime()
    return _runtime


@lru_cache
def new_request_id() -> str:
    from uuid import uuid4

    return uuid4().hex
