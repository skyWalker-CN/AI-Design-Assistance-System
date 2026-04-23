"""系统配置路由"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.deps import get_db, require_admin
from app.models import User
from app.schemas import SystemConfigUpdateRequest
from app.services import AuditService, SystemConfigService, serialize_system_config

router = APIRouter(prefix="/api/v1/system", tags=["系统配置"])


@router.get("/configs")
def list_configs(admin: User = Depends(require_admin), db=Depends(get_db)):
    """获取所有系统配置（仅管理员）。"""
    _ = admin
    rows = SystemConfigService(db).list_configs()
    return [serialize_system_config(row) for row in rows]


@router.put("/configs/{key}")
def update_config(
    key: str,
    payload: SystemConfigUpdateRequest,
    admin: User = Depends(require_admin),
    db=Depends(get_db),
):
    """更新系统配置（仅管理员）。"""
    row = SystemConfigService(db).upsert(key, payload.value, payload.description, admin.username)
    AuditService(db).write("system_config_updated", {"key": key}, user=admin)
    return serialize_system_config(row)
