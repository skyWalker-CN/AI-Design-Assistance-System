from __future__ import annotations

import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import SQLAlchemyError

from app.config import BASE_DIR, settings
from app.database import Base, SessionLocal, engine
from app.exceptions import (
    general_exception_handler,
    sqlalchemy_exception_handler,
    validation_exception_handler,
)
from app.logging_config import get_logger, setup_logging
from app.rate_limiter import rate_limit_middleware
from app.routes import router
from app.seed import seed_data

logger = get_logger("motor_ai")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    logger.info("应用启动", app=settings.app_name, version=settings.app_version, env=settings.app_env)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_data(db)
        db.commit()
    finally:
        db.close()
    logger.info("应用就绪")
    yield
    logger.info("应用关闭")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
    swagger_ui_parameters={"persistAuthorization": True},
    openapi_tags=[
        {"name": "系统", "description": "首页、健康检查等系统级接口"},
        {"name": "认证", "description": "用户登录、登出、Token 续期"},
        {"name": "用户管理", "description": "用户信息、密码修改、用户 CRUD（管理员）"},
        {"name": "知识库管理", "description": "知识库 CRUD、文档上传/预览/删除、知识授权"},
        {"name": "会话管理", "description": "会话创建、列表、重命名、删除、消息历史"},
        {"name": "智能问答", "description": "普通问答、流式问答（SSE）"},
        {"name": "设计搜索", "description": "基于设计参数的知识库检索"},
        {"name": "审计日志", "description": "操作日志查询（管理员）"},
        {"name": "系统配置", "description": "系统配置项管理（管理员）"},
        {"name": "仪表板", "description": "用户概览数据统计"},
    ],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    duration_ms = round((time.time() - start_time) * 1000, 2)
    logger.info(
        "请求完成",
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=duration_ms,
    )
    return response


app.middleware("http")(rate_limit_middleware)

app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(SQLAlchemyError, sqlalchemy_exception_handler)
app.add_exception_handler(Exception, general_exception_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")

templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


@app.get("/", response_class=HTMLResponse, tags=["系统"])
def index(request: Request):
    """首页 - 电机 AI 设计助手 Web 界面"""
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "app_name": settings.app_name, "app_version": settings.app_version},
    )


app.include_router(router)
