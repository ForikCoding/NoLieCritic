"""摘要/共识：提炼好评/负面共识、争议点、高分菜品，组装分析报告。

对应详细设计文档 3.5 节。
"""
from __future__ import annotations

from app.models.models import AnalysisReport, AuthenticityScore, Merchant


def build_report(
    merchant: Merchant,
    score: AuthenticityScore,
    sentiment: dict,
) -> AnalysisReport:
    """组装分析报告（未提交）。

    调用方需先 flush score 使其有 id。

    TODO:
      - 从语义结果提炼 positive_consensus / negative_consensus
        （规则：提及率 ≥30% 且情感同向 → 共识）
      - 提炼 controversy（好差评分歧点）
      - 提炼 top_dishes（好评提及率最高菜品）
    """
    return AnalysisReport(
        merchant_id=merchant.id,
        score_id=score.id,
        dimensions=sentiment.get("dimensions"),
        keywords=sentiment.get("keywords"),
        positive_consensus=[],   # TODO
        negative_consensus=[],   # TODO
        controversy=[],          # TODO
        top_dishes=[],           # TODO
    )
