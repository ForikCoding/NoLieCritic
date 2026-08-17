"""分析编排：虚假识别 → 可信度 → 评分 → 语义分析 → 报告。

对应详细设计文档 3.8 节与 6.2 时序。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine import credibility, fake_detection, scoring, sentiment, summary
from app.models.models import AnalysisReport, AnalysisTask, Merchant, Review, TaskStatus, User


def run_analysis(
    session: Session,
    merchant_id: int,
    task: AnalysisTask | None = None,
) -> AnalysisReport:
    """执行完整分析流程，返回报告（调用方负责 commit）。

    编排顺序：
      ① 用户级识别 detect_fake_users（刷评论账号标记）
      ② 单条评论识别 detect_fake（8 特征 + 规则打分 + 用户反哺）
      ③ 可信度标识 label_all
      ④ 真实性评分 score_merchant（6 维加权）
      ⑤ 语义分析 analyze_sentiment（仅真实评论）
      ⑥ 组装报告 build_report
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

    # ① 该商家的用户 + 它们的所有评论（跨商家聚合，供用户级识别）
    user_ids = {r.user_id for r in reviews if r.user_id}
    users: list[User] = []
    reviews_by_user: dict[int, list[Review]] = {}
    if user_ids:
        users = session.execute(
            select(User).where(User.id.in_(user_ids))
        ).scalars().all()
        all_user_reviews = session.execute(
            select(Review).where(Review.user_id.in_(user_ids))
        ).scalars().all()
        for r in all_user_reviews:
            reviews_by_user.setdefault(r.user_id, []).append(r)

    # ② 用户级识别（刷评论账号标记）
    fake_detection.detect_fake_users(users, reviews_by_user)

    # ③ 单条评论识别（带 fake_user_ids 反哺）
    fake_user_ids = {u.id for u in users if u.is_fake_account}
    fake_detection.detect_fake(reviews, fake_user_ids=fake_user_ids)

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
