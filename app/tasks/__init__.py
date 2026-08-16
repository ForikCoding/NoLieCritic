"""异步任务：worker 轮询 MySQL 任务表。"""
from app.tasks import worker

__all__ = ["worker"]
