"""笔记服务：生成笔记。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.generator.note import NoteOptions, generate_note
from app.models.models import AnalysisReport, AuthenticityScore, Merchant, Note


def create_note(
    session: Session,
    report_id: int,
    opts: NoteOptions | None = None,
) -> Note:
    """基于报告生成一篇笔记（未 commit，调用方负责提交）。

    查询报告 + 关联的评分 + 商家，传给笔记生成（分页需要评分/商家数据）。
    """
    report = session.get(AnalysisReport, report_id)
    if report is None:
        raise ValueError(f"报告不存在: {report_id}")

    score = session.get(AuthenticityScore, report.score_id) if report.score_id else None
    merchant = session.get(Merchant, report.merchant_id)

    note = generate_note(report, score, merchant, opts)
    session.add(note)
    session.flush()
    return note
