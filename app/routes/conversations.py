from __future__ import annotations

import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select

from app.deps import get_current_user, get_db
from app.models import Conversation, Message, User
from app.schemas import ConversationCreateRequest, ConversationUpdateRequest
from app.services import AuditService, serialize_conversation, serialize_message

router = APIRouter(prefix="/api/v1/conversations", tags=["会话管理"])


@router.post("/")
def create_conversation(payload: ConversationCreateRequest, user: User = Depends(get_current_user), db=Depends(get_db)):
    conv = Conversation(
        user_id=user.id,
        title=payload.title,
        selected_kb_ids=json.dumps(payload.knowledge_base_ids, ensure_ascii=False),
    )
    db.add(conv)
    db.flush()
    AuditService(db).write("conversation_created", {"conversation_id": conv.id}, user=user)
    return serialize_conversation(conv)


@router.get("/")
def list_conversations(user: User = Depends(get_current_user), db=Depends(get_db)):
    rows = db.execute(
        select(Conversation).where(Conversation.user_id == user.id).order_by(desc(Conversation.updated_at))
    ).scalars().all()
    return [serialize_conversation(row) for row in rows]


@router.patch("/{conversation_id}")
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdateRequest,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    conv = db.execute(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    conv.title = payload.title
    db.flush()
    AuditService(db).write("conversation_renamed", {"conversation_id": conv.id, "title": conv.title}, user=user)
    return serialize_conversation(conv)


@router.delete("/{conversation_id}")
def delete_conversation(conversation_id: str, user: User = Depends(get_current_user), db=Depends(get_db)):
    conv = db.execute(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    for row in db.execute(select(Message).where(Message.conversation_id == conv.id)).scalars().all():
        db.delete(row)
    db.delete(conv)
    AuditService(db).write("conversation_deleted", {"conversation_id": conversation_id}, user=user)
    return {"ok": True}


@router.get("/{conversation_id}/messages")
def conversation_messages(conversation_id: str, user: User = Depends(get_current_user), db=Depends(get_db)):
    conv = db.execute(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    rows = db.execute(select(Message).where(Message.conversation_id == conv.id).order_by(Message.created_at)).scalars().all()
    return [serialize_message(row) for row in rows]
