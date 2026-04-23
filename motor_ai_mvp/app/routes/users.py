from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select

from app.deps import get_current_user, get_db, require_admin
from app.models import User
from app.schemas import PasswordChangeRequest, UserCreateRequest, UserUpdateRequest
from app.services import AuthService, KnowledgeService, serialize_user, serialize_kb

router = APIRouter(prefix="/api/v1/users", tags=["用户管理"])


@router.get("/me")
def get_me(user: User = Depends(get_current_user), db=Depends(get_db)):
    """获取当前登录用户的信息和可访问的知识库。"""
    accessible = KnowledgeService(db).accessible_knowledge_bases(user)
    return {"user": serialize_user(user), "knowledge_bases": [serialize_kb(kb) for kb in accessible]}


@router.put("/me/password")
def change_password(
    payload: PasswordChangeRequest,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    """修改当前用户的密码。"""
    if not AuthService(db).verify_current_password(user, payload.current_password):
        raise HTTPException(status_code=400, detail="原密码不正确")
    AuthService(db).update_user_password(user, payload.new_password)
    return {"message": "密码修改成功"}


@router.get("/")
def list_users(admin: User = Depends(require_admin), db=Depends(get_db)):
    """获取所有用户列表（仅管理员）。"""
    _ = admin
    rows = db.execute(select(User).order_by(desc(User.permission_level), User.username)).scalars().all()
    return [serialize_user(row) for row in rows]


@router.post("/")
def create_user(payload: UserCreateRequest, admin: User = Depends(require_admin), db=Depends(get_db)):
    """创建新用户（仅管理员）。"""
    user = AuthService(db).create_user(
        payload.username,
        payload.display_name,
        payload.password,
        payload.email,
        payload.permission_level,
        payload.role_name,
    )
    return serialize_user(user)


@router.patch("/{user_id}")
def update_user(
    user_id: str,
    payload: UserUpdateRequest,
    admin: User = Depends(require_admin),
    db=Depends(get_db),
):
    """更新指定用户的信息（仅管理员）。"""
    row = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="用户不存在")
    updated = AuthService(db).update_user(row, payload.model_dump())
    return serialize_user(updated)
