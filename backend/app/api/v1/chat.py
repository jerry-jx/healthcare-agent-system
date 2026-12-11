"""Chat API：普通对话、SSE 流式对话、会话历史、人工审批恢复。"""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_db
from app.core.errors import ExternalServiceError, NotFound, ValidationError
from app.core.logging import get_logger
from app.db.session import async_db_session, db_session, get_db
from app.models import Conversation, Message, User
from app.schemas.business import ChatRequest, ConversationOut, MessageOut
from app.services.audit_service import write_audit
from app.services.idempotency import reserve_request_id

log = get_logger("api.chat")
router = APIRouter(prefix="/chat", tags=["chat"])

REVIEW_ACTIONS = {"approve", "reject"}


def _get_or_create_conversation(db: Session, user, body: ChatRequest) -> Conversation:
    if body.session_id:
        conv = db.get(Conversation, body.session_id)
        if conv is None or conv.org_id != user.org_id or conv.user_id != user.id:
            raise NotFound("会话不存在")
        return conv
    conv = Conversation(
        org_id=user.org_id,
        user_id=user.id,
        elder_id=body.elder_id,
        title=body.message[:30] or "新会话",
    )
    db.add(conv)
    db.flush()
    return conv


def _next_seq(db: Session, conversation_id: str) -> int:
    last = db.scalar(
        select(Message.seq).where(Message.conversation_id == conversation_id)
        .order_by(Message.seq.desc()).limit(1)
    )
    return (last or 0) + 1


async def _execute_graph(user, body: ChatRequest, session_id: str, request_id: str) -> dict:
    """执行/恢复主图。"""
    from app.agents.graph import graph_runtime

    runtime = graph_runtime()
    state = {
        "request_id": request_id,
        "org_id": user.org_id,
        "user_id": user.id,
        "session_id": session_id,
        "message": body.message,
        "elder_id": body.elder_id,
        "intent": body.intent,
    }
    if body.resume and body.resume.get("action") in REVIEW_ACTIONS:
        # 审批恢复路径：从 interrupt 检查点继续
        return await runtime.resume(session_id, body.resume)
    return await runtime.run(state, thread_id=session_id)


@router.post("")
async def chat(body: ChatRequest, user: CurrentUser, db: Session = Depends(get_db)):
    """同步对话（返回完整结果 + 审批状态）。"""
    request_id = body.request_id or reserve_request_id(user.org_id, "chat", body.idempotency_key)
    conv = _get_or_create_conversation(db, user, body)
    seq = _next_seq(db, conv.id)
    db.add(Message(conversation_id=conv.id, seq=seq, role="user", content=body.message))
    db.flush()

    result = await _execute_graph(user, body, conv.id, request_id)

    answer = result.get("answer") or "抱歉，处理未完成，请稍后重试。"
    meta = {
        "request_id": request_id,
        "intent": result.get("intent"),
        "citations": result.get("citations", []),
        "risk_assessment": result.get("risk_assessment"),
        "diet_plan": result.get("diet_plan"),
        "alert_event": result.get("alert_event"),
        "requires_human": result.get("requires_human", False),
        "errors": result.get("errors", []),
    }
    db.add(Message(conversation_id=conv.id, seq=seq + 1, role="assistant", content=answer, meta=meta))
    write_audit(db, org_id=user.org_id, user_id=user.id, action="chat",
                resource_type="conversation", resource_id=conv.id,
                detail={"intent": result.get("intent"), "message": body.message[:100]},
                request_id=request_id)
    return {
        "code": "OK",
        "data": {
            "session_id": conv.id,
            "request_id": request_id,
            "answer": answer,
            **meta,
        },
    }


@router.post("/stream")
async def chat_stream(body: ChatRequest, user: CurrentUser, db: Session = Depends(get_db)):
    """SSE 流式对话。事件类型：meta（意图/引用）、delta（增量）、approval（需人工审批）、error、done。"""
    request_id = body.request_id or reserve_request_id(user.org_id, "chat", body.idempotency_key)
    conv = _get_or_create_conversation(db, user, body)
    seq = _next_seq(db, conv.id)
    db.add(Message(conversation_id=conv.id, seq=seq, role="user", content=body.message))
    db.flush()
    db.commit()

    async def event_gen():
        full_answer_parts: list[str] = []
        try:
            # 先执行图（非流式部分：意图、检索、评估等），拿到最终状态
            result = await _execute_graph(user, body, conv.id, request_id)

            meta_payload = {
                "session_id": conv.id,
                "request_id": request_id,
                "intent": result.get("intent"),
                "citations": result.get("citations", []),
                "requires_human": result.get("requires_human", False),
                "alert_event": result.get("alert_event"),
            }
            yield f"event: meta\ndata: {json.dumps(meta_payload, ensure_ascii=False)}\n\n"

            if result.get("requires_human"):
                approval_payload = {
                    "answer": result.get("answer"),
                    "alert_event": result.get("alert_event"),
                    "risk_summary": (result.get("risk_assessment") or {}).get("risk_summary"),
                }
                yield f"event: approval\ndata: {json.dumps(approval_payload, ensure_ascii=False)}\n\n"

            answer = result.get("answer") or ""
            # 流式输出 answer 分片（保持最终元数据 done 事件）
            chunk_size = 24
            for i in range(0, len(answer), chunk_size):
                piece = answer[i:i + chunk_size]
                full_answer_parts.append(piece)
                yield f"event: delta\ndata: {json.dumps({'text': piece}, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0.02)

            yield "event: done\ndata: {}\n\n"

            # 持久化 assistant 消息
            async with async_db_session() as session:
                session.add(Message(
                    conversation_id=conv.id, seq=seq + 1, role="assistant",
                    content=answer,
                    meta={
                        "request_id": request_id,
                        "intent": result.get("intent"),
                        "citations": result.get("citations", []),
                        "requires_human": result.get("requires_human", False),
                    },
                ))
                session.commit()
        except ExternalServiceError as exc:
            yield f"event: error\ndata: {json.dumps({'code': exc.code, 'message': exc.message}, ensure_ascii=False)}\n\n"
        except Exception as exc:  # noqa: BLE001
            log.error("chat stream error", extra={"ctx": {"error": str(exc)[:200], "request_id": request_id}})
            yield f"event: error\ndata: {json.dumps({'code': 'INTERNAL_ERROR', 'message': '服务内部错误'}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/resume")
async def resume(body: ChatRequest, user: CurrentUser, db: Session = Depends(get_db)):
    """人工审批后恢复运行（独立于对话流）。"""
    if not body.session_id:
        raise ValidationError("缺少 session_id（thread_id）")
    if not body.resume or body.resume.get("action") not in REVIEW_ACTIONS:
        raise ValidationError("resume.action 必须为 approve 或 reject")
    conv = db.get(Conversation, body.session_id)
    if conv is None or conv.org_id != user.org_id:
        raise NotFound("会话不存在")

    request_id = body.request_id or reserve_request_id(user.org_id, "chat", body.idempotency_key or f"resume:{conv.id}")
    result = await _execute_graph(user, body, conv.id, request_id)
    write_audit(db, org_id=user.org_id, user_id=user.id, action=f"chat_resume_{body.resume.get('action')}",
                resource_type="conversation", resource_id=conv.id,
                detail={"comment": body.resume.get("comment")},
                request_id=request_id)
    return {
        "code": "OK",
        "data": {
            "session_id": conv.id,
            "request_id": request_id,
            "answer": result.get("answer"),
            "notification_tasks": result.get("notification_tasks", []),
            "alert_event": result.get("alert_event"),
        },
    }


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(user: CurrentUser, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.org_id == user.org_id, Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc()).limit(50)
    ).all()
    return [ConversationOut.model_validate(r, from_attributes=True) for r in rows]


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
def get_messages(conversation_id: str, user: CurrentUser, db: Session = Depends(get_db)):
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.org_id != user.org_id or conv.user_id != user.id:
        raise NotFound("会话不存在")
    rows = db.scalars(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.seq)
    ).all()
    return [MessageOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/conversations/{conversation_id}/archive")
def archive_conversation(conversation_id: str, user: CurrentUser, db: Session = Depends(get_db)):
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.org_id != user.org_id or conv.user_id != user.id:
        raise NotFound("会话不存在")
    conv.status = "archived"
    return {"code": "OK"}
