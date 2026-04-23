from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select

from app.database import SessionLocal
from app.models import PermissionLevel, SessionToken, User
from app.security import decode_token


def get_db():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


security = HTTPBearer(scheme_name="Bearer", description="JWT Token 认证")


def get_current_user(
    auth: HTTPAuthorizationCredentials = Depends(security), db=Depends(get_db)
) -> User:
    if not auth or not auth.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少 Bearer Token")
    payload = decode_token(auth.credentials)
    user = db.execute(select(User).where(User.id == payload["sub"])).scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在或已停用")
    session = db.execute(select(SessionToken).where(SessionToken.token_jti == payload["jti"])).scalar_one_or_none()
    if not session or session.is_revoked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录会话已失效")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.permission_level < PermissionLevel.L5:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅管理员可访问")
    return user


def require_permission(min_level: int):
    def _checker(user: User = Depends(get_current_user)) -> User:
        if user.permission_level < min_level:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="权限不足")
        return user

    return _checker
