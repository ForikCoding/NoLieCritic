"""笔记服务：生成笔记。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.generator.note import NoteOptions, generate_note
from app.models.models import AnalysisReport, Note


def create_note(
    session: Session,
    report_id: int,
    opts: NoteOptions | None = None,
) -> Note:
    """基于报告生成一篇笔记（未 commit，调用方负责提交）。"""
    report = session.get(AnalysisReport, report_id)
    if report is None:
        raise ValueError(f"报告不存在: {report_id}")

    note = generate_note(report, opts)
    session.add(note)
    session.flush()
    return note
