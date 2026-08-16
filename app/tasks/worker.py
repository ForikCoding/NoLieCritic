"""任务 worker：轮询 analysis_tasks 表（无 Redis 的任务队列）。

对应详细设计文档 3.8.2 节。
"""
from __future__ import annotations

import time
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session_factory
from app.models.models import AnalysisTask, TaskStatus
from app.services.analyzer import run_analysis


def _claim_task(session: Session) -> AnalysisTask | None:
    """取一个 PENDING 任务，立即置为 ANALYZING（防止并发重复消费）。"""
    task = session.execute(
        select(AnalysisTask)
        .where(AnalysisTask.status == TaskStatus.PENDING)
        .order_by(AnalysisTask.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).scalar_one_or_none()

    if task is not None:
        task.status = TaskStatus.ANALYZING
        session.commit()
    return task


def _run_one(task_id: int) -> None:
    factory = get_session_factory()
    with factory() as session:
        task = session.get(AnalysisTask, task_id)
        try:
            run_analysis(session, task.merchant_id, task)
            # TODO: 默认生成一篇笔记（可选，或由前端显式触发）
            task.status = TaskStatus.SUCCESS
            task.progress = 100
            task.finished_at = datetime.now()
            session.commit()
        except Exception as exc:  # noqa: BLE001
            session.rollback()
            task = session.get(AnalysisTask, task_id)
            task.status = TaskStatus.FAILED
            task.error = str(exc)
            task.finished_at = datetime.now()
            session.commit()


def run_forever() -> None:
    """worker 主循环。"""
    settings = get_settings()
    factory = get_session_factory()
    while True:
        with factory() as session:
            task = _claim_task(session)
        if task is None:
            time.sleep(settings.worker_poll_interval)
            continue
        _run_one(task.id)


if __name__ == "__main__":
    run_forever()
