"""文档解析与分块：PDF/DOCX/TXT/MD -> 带 page_or_section 的文本块。"""
from __future__ import annotations

import io
import re

from app.core.errors import ValidationError


def parse_document(doc_type: str, raw: bytes) -> list[tuple[str, str]]:
    """返回 [(section_label, text)]。section 为页码或章节标记。"""
    doc_type = doc_type.lower()
    if doc_type == "pdf":
        return _parse_pdf(raw)
    if doc_type == "docx":
        return _parse_docx(raw)
    if doc_type in ("txt", "md"):
        return _parse_text(raw)
    raise ValidationError(f"不支持的文档类型: {doc_type}")


def _parse_pdf(raw: bytes) -> list[tuple[str, str]]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(raw))
    except Exception as exc:  # noqa: BLE001
        raise ValidationError(f"PDF 解析失败: {type(exc).__name__}") from exc
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append((f"第{i}页", text))
    return pages


def _parse_docx(raw: bytes) -> list[tuple[str, str]]:
    from docx import Document as DocxDocument

    try:
        doc = DocxDocument(io.BytesIO(raw))
    except Exception as exc:  # noqa: BLE001
        raise ValidationError(f"DOCX 解析失败: {type(exc).__name__}") from exc
    sections: list[tuple[str, str]] = []
    current_label = "正文"
    buf: list[str] = []
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = (para.style.name or "").lower() if para.style is not None else ""
        if "heading" in style or ("标题" in (para.style.name or "")):
            if buf:
                sections.append((current_label, "\n".join(buf)))
                buf = []
            current_label = text[:50]
        buf.append(text)
    if buf:
        sections.append((current_label, "\n".join(buf)))
    return sections or [("正文", "")]
    # markdown 图片等内嵌对象此处不支持，属正常降级


def _parse_text(raw: bytes) -> list[tuple[str, str]]:
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return [("正文", "")]
    # MD 用标题分节
    if _looks_markdown(text):
        parts = re.split(r"\n(?=#{1,4}\s)", text)
        out = []
        for part in parts:
            lines = part.strip().splitlines()
            if not lines:
                continue
            label = lines[0].lstrip("#").strip()[:50] or "正文"
            out.append((label, "\n".join(lines[1:]).strip() or lines[0]))
        return out or [("正文", text)]
    return [("正文", text)]


def _looks_markdown(text: str) -> bool:
    return bool(re.search(r"^#{1,4}\s+\S", text, re.MULTILINE))


def chunk_sections(
    sections: list[tuple[str, str]],
    chunk_size: int = 600,
    overlap: int = 80,
) -> list[tuple[str, str]]:
    """按段落聚合 + 滑窗切分。返回 [(section_label, chunk_text)]。"""
    chunks: list[tuple[str, str]] = []
    for label, text in sections:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
        buf = ""
        for para in paragraphs:
            if len(para) > chunk_size:
                # 超长段落滑窗切分
                if buf:
                    chunks.append((label, buf))
                    buf = ""
                step = max(chunk_size - overlap, 100)
                for start in range(0, len(para), step):
                    piece = para[start:start + chunk_size]
                    if len(piece) >= 30 or start == 0:
                        chunks.append((label, piece))
                continue
            if len(buf) + len(para) + 1 > chunk_size and buf:
                chunks.append((label, buf))
                buf = buf[-overlap:] if overlap < len(buf) else ""
                if buf:
                    buf += "\n"
            buf = (buf + "\n" + para).strip() if buf else para
        if buf.strip():
            chunks.append((label, buf.strip()))
    return chunks
