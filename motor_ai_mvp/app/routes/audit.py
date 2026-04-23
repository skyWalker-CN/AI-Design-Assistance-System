"""审计日志查询路由"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import desc, select

from app.deps import get_db, require_admin
from app.models import AuditLog, User
from app.schemas import AuditQueryRequest
from app.services import serialize_audit

router = APIRouter(prefix="/api/v1/audit", tags=["审计日志"])


@router.post("/query")
def audit_logs(payload: AuditQueryRequest, admin: User = Depends(require_admin), db=Depends(get_db)):
    """查询审计日志（仅管理员）。"""
    _ = admin
    stmt = select(AuditLog).order_by(desc(AuditLog.id))
    if payload.event_type:
        stmt = stmt.where(AuditLog.event_type == payload.event_type)
    if payload.username:
        stmt = stmt.where(AuditLog.user_name == payload.username)
    rows = db.execute(stmt.limit(payload.limit)).scalars().all()
    return [serialize_audit(row) for row in rows]
