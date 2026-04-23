"""路由模块入口 - 将所有 API 路由按功能拆分为独立模块"""
from __future__ import annotations

from fastapi import APIRouter

from app.routes.audit import router as audit_router
from app.routes.auth import router as auth_router
from app.routes.chat import router as chat_router
from app.routes.conversations import router as conversations_router
from app.routes.dashboard import router as dashboard_router
from app.routes.design import router as design_router
from app.routes.knowledge import router as knowledge_router
from app.routes.system import router as system_router
from app.routes.users import router as users_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(users_router)
router.include_router(knowledge_router)
router.include_router(conversations_router)
router.include_router(chat_router)
router.include_router(design_router)
router.include_router(audit_router)
router.include_router(dashboard_router)
router.include_router(system_router)
