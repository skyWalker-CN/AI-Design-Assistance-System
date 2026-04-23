from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FILES_DIR = DATA_DIR / "files"
DATA_DIR.mkdir(exist_ok=True)
FILES_DIR.mkdir(exist_ok=True)


class Settings(BaseSettings):
    # 应用基础配置
    app_name: str = "Motor AI Assistant"
    app_version: str = "1.2.0"
    app_env: str = "development"
    secret_key: str = "dev-only-secret-key-change-in-production-2026"
    token_expire_minutes: int = 480
    stream_delay: float = 0.008

    # 数据库配置
    database_url: str = f"sqlite:///{(DATA_DIR / 'motor_ai.db').as_posix()}"
    sql_echo: bool = False

    # CORS 配置
    allowed_origins: list[str] = ["*"]

    # LDAP 配置
    ldap_enabled: bool = False
    ldap_server: str = ""
    ldap_bind_dn: Optional[str] = None
    ldap_bind_password: Optional[str] = None
    ldap_base_dn: str = ""

    # 外部初答服务
    external_draft_enabled: bool = False
    external_draft_url: str = ""
    external_draft_timeout: int = 10

    # LLM 配置
    local_llm_enabled: bool = False
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "deepseek-r1:70b"
    ollama_embed_model: str = "bge-m3"
    ollama_timeout: int = 60

    # Redis（预留）
    redis_url: str = "redis://127.0.0.1:6379/0"

    # Milvus（预留）
    milvus_uri: str = "http://127.0.0.1:19530"

    # MinIO（预留）
    minio_endpoint: str = "127.0.0.1:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "motor-documents"

    # 系统提示词
    default_system_prompt: str = (
        "你是公司内部的电机 AI 设计助手。回答必须优先依据本地知识库，"
        "给出结论摘要、分析过程、引用来源和后续建议。"
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"

    def model_post_init(self, __context) -> None:
        # 解析 allowed_origins（支持 JSON 格式的环境变量）
        if isinstance(self.allowed_origins, str):
            try:
                parsed = json.loads(self.allowed_origins)
                if isinstance(parsed, list):
                    self.allowed_origins = parsed
            except json.JSONDecodeError:
                self.allowed_origins = [x.strip() for x in self.allowed_origins.split(",") if x.strip()]


settings = Settings()
