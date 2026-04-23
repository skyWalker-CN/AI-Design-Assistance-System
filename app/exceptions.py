from __future__ import annotations

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError


async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """处理请求参数校验失败"""
    return JSONResponse(
        status_code=422,
        content={
            "code": 422,
            "message": "请求参数校验失败",
            "details": exc.errors(),
        },
    )


async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
    """处理数据库异常"""
    return JSONResponse(
        status_code=500,
        content={
            "code": 500,
            "message": "数据库操作失败，请稍后重试",
        },
    )


async def general_exception_handler(request: Request, exc: Exception):
    """处理未捕获的通用异常"""
    return JSONResponse(
        status_code=500,
        content={
            "code": 500,
            "message": "服务器内部错误",
            "detail": str(exc) if hasattr(exc, "__str__") else None,
        },
    )
