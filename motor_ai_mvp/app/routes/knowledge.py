"""知识库和文档管理路由"""
from __future__ import annotations

import re
import zipfile
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select

from app.deps import get_current_user, get_db, require_admin, require_permission
from app.models import Document, DocumentChunk, KnowledgeBase
from app.schemas import GrantKnowledgeRequest, KnowledgeBaseCreateRequest, KnowledgeBaseUpdateRequest
from app.services import AuditService, KnowledgeService, serialize_document, serialize_kb

router = APIRouter(prefix="/api/v1/knowledge", tags=["知识库管理"])


def read_uploaded_text(upload: UploadFile) -> str:
    raw = upload.file.read()
    lower = upload.filename.lower()
    if lower.endswith((".txt", ".md")):
        return raw.decode("utf-8", errors="ignore")
    if lower.endswith(".docx"):
        with zipfile.ZipFile(BytesIO(raw)) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")
        return re.sub(r"<[^>]+>", "", xml)
    return raw.decode("utf-8", errors="ignore")


@router.get("/bases")
def list_kbs(user=Depends(get_current_user), db=Depends(get_db)):
    return [serialize_kb(kb) for kb in KnowledgeService(db).accessible_knowledge_bases(user)]


@router.post("/bases")
def create_kb(payload: KnowledgeBaseCreateRequest, admin=Depends(require_admin), db=Depends(get_db)):
    kb = KnowledgeService(db).create_kb(
        payload.name,
        payload.description,
        payload.permission_level,
        payload.domain,
        payload.collection_name,
    )
    AuditService(db).write("knowledge_base_created", serialize_kb(kb), user=admin)
    return serialize_kb(kb)


@router.patch("/bases/{kb_id}")
def update_kb(kb_id: str, payload: KnowledgeBaseUpdateRequest, admin=Depends(require_admin), db=Depends(get_db)):
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id)).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")
    updated = KnowledgeService(db).update_kb(kb, payload.model_dump())
    AuditService(db).write("knowledge_base_updated", {"kb_id": kb_id, **payload.model_dump()}, user=admin)
    return serialize_kb(updated)


@router.post("/grants")
def grant_kb(payload: GrantKnowledgeRequest, admin=Depends(require_admin), db=Depends(get_db)):
    grant = KnowledgeService(db).grant(payload.user_id, payload.knowledge_base_id, admin.username)
    AuditService(db).write("knowledge_granted", payload.model_dump(), user=admin)
    return {"id": grant.id, **payload.model_dump()}


@router.get("/bases/{kb_id}/documents")
def list_kb_documents(kb_id: str, user=Depends(get_current_user), db=Depends(get_db)):
    allowed_ids = {kb.id for kb in KnowledgeService(db).accessible_knowledge_bases(user)}
    if kb_id not in allowed_ids and user.permission_level < 5:
        raise HTTPException(status_code=403, detail="无权查看该知识库文档")
    rows = KnowledgeService(db).list_documents(kb_id)
    return [serialize_document(row) for row in rows]


@router.post("/documents")
def upload_document(
    knowledge_base_id: str = Form(...),
    source_url: str | None = Form(default=None),
    file: UploadFile = File(...),
    user=Depends(require_permission(3)),
    db=Depends(get_db),
):
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == knowledge_base_id)).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="知识库不存在")
    doc = KnowledgeService(db).store_document(kb, file.filename, read_uploaded_text(file), source_url)
    AuditService(db).write("document_uploaded", {"document": doc.filename, "kb": kb.name}, user=user)
    return serialize_document(doc)


@router.get("/documents/{document_id}/preview")
def preview_document(document_id: str, user=Depends(get_current_user), db=Depends(get_db)):
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == doc.knowledge_base_id)).scalar_one()
    allowed_ids = {row.id for row in KnowledgeService(db).accessible_knowledge_bases(user)}
    if kb.id not in allowed_ids and user.permission_level < 5:
        raise HTTPException(status_code=403, detail="无权查看该文档")
    content = Path(doc.file_path).read_text(encoding="utf-8", errors="ignore")
    return {
        "document": doc.filename,
        "knowledge_base": kb.name,
        "preview": content[:5000],
        "source_url": doc.source_url,
    }


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, user=Depends(require_permission(3)), db=Depends(get_db)):
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    kb = db.execute(select(KnowledgeBase).where(KnowledgeBase.id == doc.knowledge_base_id)).scalar_one_or_none()
    if kb and user.permission_level < 3:
        raise HTTPException(status_code=403, detail="无权删除该文档")
    file_path = Path(doc.file_path)
    if file_path.exists():
        file_path.unlink()
    for chunk in db.execute(select(DocumentChunk).where(DocumentChunk.document_id == document_id)).scalars().all():
        db.delete(chunk)
    kb.doc_count = max(0, kb.doc_count - 1) if kb else 0
    db.delete(doc)
    AuditService(db).write("document_deleted", {"document_id": document_id, "filename": doc.filename}, user=user)
    return {"ok": True}
