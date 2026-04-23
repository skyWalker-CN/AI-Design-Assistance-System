"""认证相关路由：登录、登出、Token 续期"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from app.deps import get_db
from app.models import SessionToken, User
from app.schemas import LoginRequest, LogoutRequest, PasswordChangeRequest
from app.security import create_token, decode_token
from app.services import AuditService, AuthService, serialize_user

router = APIRouter(prefix="/api/v1/auth", tags=["认证"])


@router.post("/login")
def login(payload: LoginRequest, request: Request, db=Depends(get_db)):
    """用户登录，返回 JWT Token 和用户信息。"""
    auth = AuthService(db)
    user = auth.authenticate(payload.username, payload.password)
    if not user:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    token, jti, expires_at = create_token(
        {"sub": user.id, "username": user.username, "permission_level": user.permission_level}
    )
    session = auth.save_session(
        user,
        jti,
        expires_at,
        request.client.host if request.client else None,
        request.headers.get("user-agent"),
    )
    AuditService(db).write("login", {"username": user.username}, user=user, session_id=session.token_jti)
    return {"access_token": token, "token_type": "bearer", "user": serialize_user(user)}


@router.post("/logout")
def logout(
    payload: LogoutRequest,
    authorization: str | None = Header(default=None),
    db=Depends(get_db),
):
    """用户登出，撤销当前 Token。"""
    if authorization:
        token = authorization.removeprefix("Bearer ").strip()
        session = AuthService(db).revoke_session(token) if token else None
        user = db.execute(
            select(User).where(User.id == decode_token(token)["sub"])
        ).scalar_one_or_none()
        AuditService(db).write(
            "logout",
            {
                "username": user.username if user else "unknown",
                "token_jti": payload.token_jti or (session.token_jti if session else None),
            },
            user=user,
        )
    return {"ok": True}


@router.post("/refresh")
def refresh_token(
    authorization: str | None = Header(default=None),
    db=Depends(get_db),
):
    """Token 续期：验证当前 Token 有效后返回新 Token，无需重新登录。"""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="缺少 Bearer Token")
    token = authorization.removeprefix("Bearer ").strip()
    payload_data = decode_token(token)
    user = db.execute(select(User).where(User.id == payload_data["sub"])).scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="用户不存在或已停用")
    session = db.execute(
        select(SessionToken).where(SessionToken.token_jti == payload_data["jti"])
    ).scalar_one_or_none()
    if not session or session.is_revoked:
        raise HTTPException(status_code=401, detail="登录会话已失效")
    new_token, new_jti, expires_at = create_token(
        {"sub": user.id, "username": user.username, "permission_level": user.permission_level}
    )
    return {"access_token": new_token, "token_type": "bearer", "expires_at": expires_at.isoformat()}
