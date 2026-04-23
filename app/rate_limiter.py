"""请求频率限制中间件"""
from __future__ import annotations

import time
from collections import defaultdict
from typing import Literal

from fastapi import Request, Response
from fastapi.responses import JSONResponse

RateLimitKey = str
RateLimitType = Literal["login", "chat", "upload", "default"]


class RateLimitConfig:
    configs: dict[RateLimitType, tuple[int, int]] = {
        "login": (5, 60),
        "chat": (30, 60),
        "upload": (10, 60),
        "default": (100, 60),
    }

rate_limit_store: dict[str, list[float]] = defaultdict(list)


async def rate_limit_middleware(request: Request, call_next):
    path = request.url.path

    if path.startswith("/api/v1/auth/login"):
        limit_type: RateLimitType = "login"
    elif path.startswith("/api/v1/chat"):
        limit_type = "chat"
    elif path.startswith("/api/v1/knowledge/documents") and request.method == "POST":
        limit_type = "upload"
    else:
        limit_type = "default"

    max_requests, window_seconds = RateLimitConfig.configs[limit_type]

    client_ip = request.client.host if request.client else "unknown"
    key = f"{client_ip}:{path}"
    now = time.time()

    rate_limit_store[key] = [t for t in rate_limit_store[key] if now - t < window_seconds]

    if len(rate_limit_store[key]) >= max_requests:
        retry_after = int(window_seconds - (now - rate_limit_store[key][0]))
        return JSONResponse(
            status_code=429,
            content={
                "detail": "请求过于频繁，请稍后再试",
                "retry_after": retry_after,
            },
            headers={"Retry-After": str(retry_after)},
        )

    rate_limit_store[key].append(now)
    response: Response = await call_next(request)
    response.headers["X-RateLimit-Limit"] = str(max_requests)
    response.headers["X-RateLimit-Remaining"] = str(max_requests - len(rate_limit_store[key]))
    return response
