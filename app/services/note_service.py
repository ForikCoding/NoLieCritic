"""笔记服务：生成笔记。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.errors import CODE_LLM_ANALYSIS_REQUIRED, BusinessError
from app.generator.note import NoteOptions, generate_note
from app.models.models import AnalysisReport, AuthenticityScore, Merchant, Note


def create_note(
    session: Session,
    report_id: int,
    opts: NoteOptions | None = None,
) -> Note:
    """基于报告生成一篇笔记（未 commit，调用方负责提交）。

    查询报告 + 关联的评分 + 商家，传给笔记生成（分页需要评分/商家数据）。
    生成前检查报告是否已完成 LLM 分析（dimensions/共识等由 analyze_llm 填充），
    未完成则提示用户先进行 AI 语义分析。
    """
    report = session.get(AnalysisReport, report_id)
    if report is None:
        raise ValueError(f"报告不存在: {report_id}")

    # LLM 分析未完成：报告骨架的 dimensions/consensus 是 None
    # 注：容忍空 dict/空 list（LLM 输出空但任务已执行），不拦截生成笔记
    if not isinstance(report.dimensions, dict) or not isinstance(report.positive_consensus, list):
        raise BusinessError(
            CODE_LLM_ANALYSIS_REQUIRED,
            "报告尚未完成 AI 语义分析，请先点击「AI 语义分析」后再生成笔记",
        )

    score = session.get(AuthenticityScore, report.score_id) if report.score_id else None
    merchant = session.get(Merchant, report.merchant_id)

    note = generate_note(report, score, merchant, opts)
    session.add(note)
    session.flush()
    return note
