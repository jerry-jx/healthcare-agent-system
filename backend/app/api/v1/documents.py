"""知识库文档 API：上传、列表、重建索引、停用、版本详情。"""
from __future__ import annotations

from typing import Annotated

import hashlib
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import CurrentUser, get_db, require_admin, require_roles, require_staff
from app.core.errors import NotFound, ValidationError
from app.models import Document, OutboxJob, User
from app.schemas.business import DocumentOut
from app.schemas.common import PageData, PageMeta
from app.services.audit_service import write_audit

# 类型别名（兼容 from __future__ import annotations 的字符串注解解析）
ElderManagerUser = Annotated[User, Depends(require_roles("ORG_ADMIN", "CAREGIVER", "PLATFORM_ADMIN"))]
ReviewerUser = Annotated[User, Depends(require_roles("CAREGIVER", "ORG_ADMIN", "PLATFORM_ADMIN"))]
OrgAdminUser = Annotated[User, Depends(require_roles("ORG_ADMIN", "PLATFORM_ADMIN"))]
AuditReaderUser = Annotated[User, Depends(require_roles("ORG_ADMIN", "PLATFORM_ADMIN", "AUDITOR"))]
StaffUser = Annotated[User, Depends(require_staff)]
AdminOnlyUser = Annotated[User, Depends(require_admin)]

router = APIRouter(prefix="/documents", tags=["documents"])

UPLOAD_DIR = Path("data/uploads")


def _upload_dir() -> Path:
    path = UPLOAD_DIR / datetime.now(UTC).strftime("%Y%m")
    path.mkdir(parents=True, exist_ok=True)
    return path


@router.post("/upload", response_model=DocumentOut)
async def upload_document(
    user: ElderManagerUser,
    file: UploadFile = File(...),
    title: str | None = None,
    source: str | None = None,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    filename = file.filename or "document"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in settings.upload_ext_list:
        raise ValidationError(f"不支持的文件类型: {ext}（允许 {', '.join(settings.upload_ext_list)}）")
    raw = await file.read()
    if len(raw) > settings.upload_max_bytes:
        raise ValidationError(f"文件超过大小限制 {settings.upload_max_bytes // 1024 // 1024}MB")
    if not raw:
        raise ValidationError("文件内容为空")

    content_hash = hashlib.sha256(raw).hexdigest()
    # 同机构同内容去重：返回已有文档
    dup = db.scalar(
        select(Document).where(
            Document.org_id == user.org_id,
            Document.content_hash == content_hash,
            Document.status != "disabled",
        )
    )
    if dup is not None:
        raise ValidationError(f"内容与已有文档《{dup.title}》重复（文档ID {dup.id}）")

    path = _upload_dir() / f"{uuid.uuid4().hex}.{ext}"
    path.write_bytes(raw)

    document = Document(
        org_id=user.org_id,
        title=(title or filename)[:200],
        doc_type=ext,
        version_no=1,
        status="uploaded",
        source=source or filename,
        file_path=str(path),
        file_size=len(raw),
        content_hash=content_hash,
        uploaded_by=user.id,
    )
    db.add(document)
    db.flush()
    # 提交索引任务到 outbox（异步执行）
    db.add(OutboxJob(
        task_type="index_document",
        payload={"document_id": document.id, "org_id": user.org_id},
        unique_key=f"index_doc:{document.id}",
    ))
    write_audit(db, org_id=user.org_id, user_id=user.id, action="document_uploaded",
                resource_type="document", resource_id=document.id,
                detail={"title": document.title, "size": len(raw)})
    db.flush()
    return DocumentOut.model_validate(document, from_attributes=True)


@router.get("", response_model=PageData[DocumentOut])
def list_documents(
    user: CurrentUser,
    db: Session = Depends(get_db),
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = select(Document).where(Document.org_id == user.org_id)
    if status:
        stmt = stmt.where(Document.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Document.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return PageData(
        items=[DocumentOut.model_validate(r, from_attributes=True) for r in rows],
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: str, user: CurrentUser, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if doc is None or doc.org_id != user.org_id:
        raise NotFound("文档不存在")
    return DocumentOut.model_validate(doc, from_attributes=True)


@router.post("/{document_id}/reindex", response_model=DocumentOut)
def reindex_document(
    user: ElderManagerUser,
    document_id: str,
    db: Session = Depends(get_db),
):
    doc = db.get(Document, document_id)
    if doc is None or doc.org_id != user.org_id:
        raise NotFound("文档不存在")
    if not doc.file_path or not Path(doc.file_path).exists():
        raise ValidationError("原始文件缺失，无法重建索引")
    doc.status = "indexing"
    db.add(OutboxJob(
        task_type="index_document",
        payload={"document_id": doc.id, "org_id": user.org_id},
        unique_key=f"index_doc:{doc.id}:{uuid.uuid4().hex[:8]}",
    ))
    write_audit(db, org_id=user.org_id, user_id=user.id, action="document_reindex",
                resource_type="document", resource_id=doc.id)
    db.flush()
    return DocumentOut.model_validate(doc, from_attributes=True)


@router.post("/{document_id}/disable", response_model=DocumentOut)
def disable_document(
    user: OrgAdminUser,
    document_id: str,
    db: Session = Depends(get_db),
):
    doc = db.get(Document, document_id)
    if doc is None or doc.org_id != user.org_id:
        raise NotFound("文档不存在")
    doc.status = "disabled"
    write_audit(db, org_id=user.org_id, user_id=user.id, action="document_disabled",
                resource_type="document", resource_id=doc.id)
    db.flush()
    return DocumentOut.model_validate(doc, from_attributes=True)


@router.get("/{document_id}/chunks")
def get_chunks(
    document_id: str,
    user: CurrentUser,
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
):
    from app.models import DocumentChunk

    doc = db.get(Document, document_id)
    if doc is None or doc.org_id != user.org_id:
        raise NotFound("文档不存在")
    chunks = db.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunk_index).limit(limit)
    ).all()
    return {
        "code": "OK",
        "data": [
            {
                "chunk_id": c.id,
                "chunk_index": c.chunk_index,
                "page_or_section": c.page_or_section,
                "content_hash": c.content_hash,
                "content_preview": c.content[:200],
                "has_embedding": c.embedding is not None,
            }
            for c in chunks
        ],
    }
