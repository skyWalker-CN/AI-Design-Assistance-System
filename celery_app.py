from __future__ import annotations

import os
import sys

from celery import Celery
from celery.signals import worker_ready

# 添加项目根目录到 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.config import settings

# Celery 配置
celery_app = Celery(
    "motor_ai_tasks",
    broker=getattr(settings, "celery_broker_url", "redis://127.0.0.1:6379/1"),
    backend=getattr(settings, "celery_result_backend", "redis://127.0.0.1:6379/2"),
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 单个任务最大运行时间（秒）
    worker_max_memory_per_child=512000,  # Worker 内存限制（KB）
    task_acks_late=True,  # 任务完成后再确认
    worker_prefetch_multiplier=1,  # 每次只预取一个任务
)


@worker_ready.connect
def on_worker_ready(sender, **kwargs):
    """Worker 启动时的回调"""
    print("Motor AI Celery Worker is ready!")
