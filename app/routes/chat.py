from __future__ import annotations

import json
import time
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.config import settings
from app.deps import get_current_user, get_db
from app.models import Conversation, User
from app.schemas import ChatRequest
from app.services import AuditService, ChatService, serialize_message

router = APIRouter(prefix="/api/v1/chat", tags=["智能问答"])


@router.post("/")
def chat(payload: ChatRequest, user: User = Depends(get_current_user), db=Depends(get_db)):
    conv = db.execute(
        select(Conversation).where(Conversation.id == payload.conversation_id, Conversation.user_id == user.id)
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    service = ChatService(db)
    service.persist_user_message(conv.id, payload.question)
    assistant, draft, refs = service.answer(conv, payload.question, payload.knowledge_base_ids)
    AuditService(db).write(
        "chat_completed",
        {"conversation_id": conv.id, "question": payload.question, "reference_count": len(refs)},
        user=user,
    )
    return {"message": serialize_message(assistant), "draft": draft}


@router.post("/stream")
def chat_stream(payload: ChatRequest, user: User = Depends(get_current_user), db=Depends(get_db)):
    conv = db.execute(
        select(Conversation).where(Conversation.id == payload.conversation_id, Conversation.user_id == user.id)
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="会话不存在")
    service = ChatService(db)
    service.persist_user_message(conv.id, payload.question)
    assistant, draft, refs = service.answer(conv, payload.question, payload.knowledge_base_ids)
    AuditService(db).write(
        "chat_stream_completed",
        {"conversation_id": conv.id, "question": payload.question, "reference_count": len(refs)},
        user=user,
    )

    def event_stream():
        yield f"data: {json.dumps({'type': 'draft', 'content': draft}, ensure_ascii=False)}\n\n"
        buffer = ""
        for char in assistant.content:
            buffer += char
            if len(buffer) >= 20 or char == "\n":
                yield f"data: {json.dumps({'type': 'token', 'content': buffer}, ensure_ascii=False)}\n\n"
                buffer = ""
                time.sleep(settings.stream_delay)
        if buffer:
            yield f"data: {json.dumps({'type': 'token', 'content': buffer}, ensure_ascii=False)}\n\n"
        yield f"data: {json.dumps({'type': 'done', 'message': serialize_message(assistant)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
