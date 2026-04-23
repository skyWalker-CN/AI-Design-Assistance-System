"""仪表板路由"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.deps import get_current_user, get_db
from app.models import AuditLog, Conversation, KnowledgeBase, Message, User
from app.services import KnowledgeService, serialize_user, serialize_kb

router = APIRouter(prefix="/api/v1", tags=["仪表板"])


@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db=Depends(get_db)):
    """获取用户概览数据"""
    accessible = KnowledgeService(db).accessible_knowledge_bases(user)
    conv_count = len(db.execute(select(Conversation).where(Conversation.user_id == user.id)).scalars().all())
    msg_count = len(
        db.execute(
            select(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(Conversation.user_id == user.id)
        ).scalars().all()
    )
    audit_count = len(db.execute(select(AuditLog).where(AuditLog.user_id == user.id)).scalars().all())
    return {
        "user": serialize_user(user),
        "metrics": {
            "conversation_count": conv_count,
            "message_count": msg_count,
            "knowledge_base_count": len(accessible),
            "audit_count": audit_count,
        },
        "knowledge_bases": [serialize_kb(kb) for kb in accessible],
    }
