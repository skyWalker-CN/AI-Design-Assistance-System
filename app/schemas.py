from __future__ import annotations

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class LogoutRequest(BaseModel):
    token_jti: str | None = None


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=6, description="当前密码")
    new_password: str = Field(..., min_length=6, description="新密码（最少 6 个字符）")


class ConversationCreateRequest(BaseModel):
    title: str = Field("新会话", min_length=1, max_length=255, description="会话标题")
    knowledge_base_ids: list[str] = Field(default_factory=list)


class ConversationUpdateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)


class ChatRequest(BaseModel):
    conversation_id: str
    question: str = Field(..., min_length=1, max_length=10000, description="用户问题")
    knowledge_base_ids: list[str] = Field(default_factory=list)


class KnowledgeBaseCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255, description="知识库名称")
    description: str = Field("", max_length=2000)
    permission_level: int = Field(1, ge=1, le=5)
    domain: str = Field("general", description="领域标签")
    collection_name: str | None = None


class KnowledgeBaseUpdateRequest(BaseModel):
    description: str | None = Field(None, max_length=2000)
    permission_level: int | None = Field(None, ge=1, le=5)
    domain: str | None = None
    is_active: bool | None = None


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=50, pattern=r"^[a-zA-Z0-9_]+$", description="用户名（字母数字下划线）")
    display_name: str = Field(..., min_length=1, max_length=100, description="显示名称")
    password: str = Field(..., min_length=6, description="密码（最少 6 个字符）")
    email: str | None = Field(None, description="邮箱地址")
    role_name: str = Field("设计员", max_length=100)
    permission_level: int = Field(1, ge=1, le=5)


class UserUpdateRequest(BaseModel):
    display_name: str | None = Field(None, max_length=100)
    email: str | None = None
    role_name: str | None = Field(None, max_length=100)
    permission_level: int | None = Field(None, ge=1, le=5)
    is_active: bool | None = None
    default_kb_id: str | None = None


class GrantKnowledgeRequest(BaseModel):
    user_id: str
    knowledge_base_id: str


class DesignSearchRequest(BaseModel):
    params: dict[str, str | int | float | bool]
    knowledge_base_ids: list[str] = Field(default_factory=list)
    top_k: int = Field(5, ge=1, le=50)


class AuditQueryRequest(BaseModel):
    event_type: str | None = None
    username: str | None = None
    limit: int = Field(100, ge=1, le=1000)


class SystemConfigUpdateRequest(BaseModel):
    value: dict | list | str | int | float | bool | None
    description: str | None = Field(None, max_length=2000)
