"""分析编排：虚假识别 → 可信度 → 评分 → 语义分析 → 报告。

对应详细设计文档 3.8 节与 6.2 时序。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine import credibility, fake_detection, scoring, sentiment, summary
from app.models.models import AnalysisReport, AnalysisTask, Merchant, Review, TaskStatus


def run_analysis(
    session: Session,
    merchant_id: int,
    task: AnalysisTask | None = None,
) -> AnalysisReport:
    """执行完整分析流程，返回报告（调用方负责 commit）。

    编排顺序：
      ① detect_fake    标记 is_suspected / features
      ② label_all      标注 credibility_level（供笔记引用筛选）
      ③ score_merchant 计算 6 维真实性评分
      ④ analyze_sentiment（仅真实评论）
      ⑤ build_report   组装分析报告
    """
    merchant = session.get(Merchant, merchant_id)
    if merchant is None:
        raise ValueError(f"商家不存在: {merchant_id}")

    reviews = session.execute(
        select(Review).where(Review.merchant_id == merchant_id)
    ).scalars().all()

    if task is not None:
        task.status = TaskStatus.ANALYZING
        task.progress = 10

    fake_detection.detect_fake(reviews)
    credibility.label_all(reviews)

    score = scoring.score_merchant(merchant, reviews)
    session.add(score)
    session.flush()  # 使 score.id 可用

    real_reviews = [r for r in reviews if not r.is_suspected]
    sentiment_result = sentiment.analyze_sentiment(real_reviews)

    report = summary.build_report(merchant, score, sentiment_result)
    session.add(report)
    session.flush()

    if task is not None:
        task.progress = 70

    return report
