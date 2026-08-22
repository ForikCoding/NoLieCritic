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
from app.core.logging import get_logger
from app.models.models import AnalysisTask, TaskStatus
from app.generator.note import NoteOptions
from app.services.analyzer import analyze_llm, run_analysis
from app.services.note_service import create_note

logger = get_logger("worker")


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
        task.heartbeat = datetime.now()
        session.commit()
        logger.info(f"认领任务 task_id={task.id} merchant_id={task.merchant_id} "
                    f"report_id={task.report_id} note_type={task.note_type}")
    return task


def _run_one(task_id: int) -> None:
    factory = get_session_factory()
    with factory() as session:
        task = session.get(AnalysisTask, task_id)
        started = datetime.now()
        try:
            if task.report_id and task.note_type:
                # 笔记生成任务（前端触发）：LLM 生成小红书笔记
                task.status = TaskStatus.GENERATING
                task.progress = 30
                task.heartbeat = datetime.now()
                session.commit()
                create_note(session, task.report_id, NoteOptions(note_type=task.note_type))
                task.progress = 95
            elif task.report_id:
                # LLM 分析任务（前端触发）：语义分析 + 共识提炼，回填报告
                analyze_llm(session, task.report_id, task)
            else:
                # 规则分析任务：虚假识别 / 可信度 / 评分 / 报告骨架
                run_analysis(session, task.merchant_id, task)
            task.status = TaskStatus.SUCCESS
            task.progress = 100
            task.finished_at = datetime.now()
            session.commit()
            logger.info(f"任务完成 task_id={task_id} 耗时={(datetime.now()-started).total_seconds():.1f}s")
        except Exception as exc:  # noqa: BLE001
            session.rollback()
            task = session.get(AnalysisTask, task_id)
            task.status = TaskStatus.FAILED
            task.error = str(exc)
            task.finished_at = datetime.now()
            session.commit()
            logger.error(f"任务失败 task_id={task_id} 耗时={(datetime.now()-started).total_seconds():.1f}s 错误={exc}", exc_info=True)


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
