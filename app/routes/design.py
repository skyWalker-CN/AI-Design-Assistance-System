"""设计搜索路由"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.deps import get_current_user, get_db
from app.models import User
from app.schemas import DesignSearchRequest
from app.services import DesignService, KnowledgeService

router = APIRouter(prefix="/api/v1/design", tags=["设计搜索"])


@router.post("/search")
def design_search(payload: DesignSearchRequest, user: User = Depends(get_current_user), db=Depends(get_db)):
    """基于设计参数搜索知识库"""
    allowed_ids = {kb.id for kb in KnowledgeService(db).accessible_knowledge_bases(user)}
    target_ids = [kb_id for kb_id in payload.knowledge_base_ids if kb_id in allowed_ids]
    if not target_ids:
        target_ids = list(allowed_ids)
    result = DesignService(db).search(payload.params, target_ids, payload.top_k)
    return result
