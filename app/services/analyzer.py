"""分析编排：规则部分（虚假识别 → 可信度 → 评分 → 报告骨架）。

对应详细设计文档 3.8 节与 6.2 时序。

规则部分（无 LLM 依赖）由分析任务流程执行；LLM 分析（语义分析/共识提炼）
由前端页面显式触发（见 analyze_llm），不在此流程中触发。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.engine import credibility, fake_detection, scoring, sentiment, summary
from app.models.models import (
    AnalysisReport,
    AnalysisTask,
    AuthenticityScore,
    Merchant,
    Review,
    TaskStatus,
    User,
)

logger = get_logger("analyzer")


def run_analysis(
    session: Session,
    merchant_id: int,
    task: AnalysisTask | None = None,
) -> AnalysisReport:
    """执行规则部分分析，返回报告骨架（不含 LLM 字段，调用方负责 commit）。

    幂等：该商家已有报告则直接复用（不重复分析）。
    LLM 分析（语义分析/共识提炼）由前端触发 analyze_llm，不在本流程执行。

    编排顺序：
      ① 用户级识别 detect_fake_users（刷评论账号标记）
      ② 单条评论识别 detect_fake（8 特征 + 规则打分 + 用户反哺）
      ③ 可信度标识 label_all
      ④ 真实性评分 score_merchant（6 维加权）
      ⑤ 创建报告骨架（dimensions/keywords/共识 待 LLM 分析填充）
    """
    merchant = session.get(Merchant, merchant_id)
    if merchant is None:
        raise ValueError(f"商家不存在: {merchant_id}")

    # 覆盖策略：删除该商家旧评分与旧报告（notes 随报告级联删除），重新生成
    old_scores = session.execute(
        select(AuthenticityScore).where(AuthenticityScore.merchant_id == merchant_id)
    ).scalars().all()
    for s in old_scores:
        session.delete(s)
    old_reports = session.execute(
        select(AnalysisReport).where(AnalysisReport.merchant_id == merchant_id)
    ).scalars().all()
    for r in old_reports:
        session.delete(r)  # notes 外键 ON DELETE CASCADE 随报告删除
    session.flush()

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

    # ⑤ 报告骨架（LLM 字段留空，由 analyze_llm 前端触发填充）
    report = AnalysisReport(
        merchant_id=merchant.id,
        score_id=score.id,
        dimensions=None,
        keywords=None,
        positive_consensus=[],
        negative_consensus=[],
        controversy=[],
        top_dishes=[],
    )
    session.add(report)
    session.flush()

    if task is not None:
        task.progress = 70

    return report


# 热力图最低显示阈值：mention_rate 低于此值会被前端 `toFixed(0)` 显示为「0%」，
# 与"无数据"无法区分，故直接剔除。0.005 对应「0.5%」取整为 1%，保证展示效果。
_MIN_DISPLAY_RATE = 0.005


def _word_rates(reviews: list[Review], words: list) -> list[dict]:
    """规则统计一组关键词在评论中的提及率（热力图数据）。

    兼容 LLM 返回的两种结构：字符串列表（["毛肚", ...]）或对象列表（[{"word": "毛肚"}, ...]）。
    自动过滤 mention_rate < `_MIN_DISPLAY_RATE`（即会显示为 0%）的词。
    """
    total = len(reviews) or 1
    result = []
    for item in (words or []):
        if not item:
            continue
        # 兼容字符串或 {word: ...} 两种输入
        if isinstance(item, str):
            word = item
        elif isinstance(item, dict):
            word = item.get("word")
        else:
            continue
        if not word:
            continue
        hits = sum(1 for r in reviews if word in (r.content or ""))
        rate = round(hits / total, 4)
        # 过滤掉会显示为 0% 的词（避免热力图出现无意义数据）
        if rate < _MIN_DISPLAY_RATE:
            continue
        result.append({"word": word, "mention_rate": rate})
    return result


def analyze_llm(
    session: Session,
    report_id: int,
    task: AnalysisTask | None = None,
) -> AnalysisReport:
    """LLM 分析：语义分析 + 共识提炼，回填报告（由前端页面显式触发）。

    调用方负责 commit。LLM 结果存库后固定，重复调用会覆盖更新。
    task 传入时按阶段更新 progress（供前端轮询展示进度）。
    """
    report = session.get(AnalysisReport, report_id)
    if report is None:
        raise ValueError(f"报告不存在: {report_id}")

    merchant = session.get(Merchant, report.merchant_id)
    # 按评论时间倒序（最新在前），便于语义分析/共识提炼取最新评论
    reviews = session.execute(
        select(Review)
        .where(Review.merchant_id == report.merchant_id)
        .order_by(Review.posted_at.desc())
    ).scalars().all()

    # 排除疑似虚假评论
    real_reviews = [r for r in reviews if not r.is_suspected]

    # ① 语义分析（本地模型，最耗时）
    if task is not None:
        task.status = TaskStatus.ANALYZING
        task.progress = 30
        task.heartbeat = datetime.now()
        session.commit()
    t0 = datetime.now()
    # analyze_sentiment 内部已强制 3 次重试 + 结构校验；失败会抛 BusinessError，
    # 由 routes.py 全局异常处理器转 HTTP 500 + code=50003 给前端，不再静默兜底。
    sentiment_result = sentiment.analyze_sentiment(real_reviews)
    logger.info(f"语义分析完成 merchant_id={report.merchant_id} 耗时={(datetime.now()-t0).total_seconds():.1f}s")
    report.dimensions = sentiment_result.get("dimensions")

    # 关键词规则统计提及率（热力图数据：每组关键词 → {word, mention_rate}）
    # 注意：raw_keywords 已由 sentiment.analyze_sentiment 的 _validate_keywords 保证
    # taste/environment/service/dish 四组均非空，无需在这里再校验。
    raw_keywords = sentiment_result.get("keywords") or {}
    # 记录每组数量 + 前 3 个样本，便于后续热力图展示效果排查
    group_summary = {
        g: {"count": len(items or []), "sample": (items or [])[:3]}
        for g, items in raw_keywords.items()
    }
    logger.info(f"语义分析关键词分组 merchant_id={report.merchant_id} {group_summary}")
    report.keywords = {
        group: _word_rates(real_reviews, words)
        for group, words in raw_keywords.items()
    }
    # 分步持久化：语义分析结果先落库（即使共识提炼失败/慢，刷新不丢语义结果）
    session.commit()

    # ② 共识提炼（LLM 提炼 + 规则统计提及率）
    if task is not None:
        task.progress = 70
        task.heartbeat = datetime.now()
        session.commit()
    pos_reviews = [r for r in real_reviews if r.rating is not None and float(r.rating) >= 4]
    neg_reviews = [r for r in real_reviews if r.rating is not None and float(r.rating) < 4]
    t0 = datetime.now()
    consensus = summary._extract_consensus(pos_reviews, neg_reviews, real_reviews)
    logger.info(f"共识提炼完成 merchant_id={report.merchant_id} 耗时={(datetime.now()-t0).total_seconds():.1f}s")
    report.positive_consensus = consensus["positive_consensus"]
    report.negative_consensus = consensus["negative_consensus"]
    report.controversy = consensus["controversy"]
    report.top_dishes = consensus["top_dishes"]

    if task is not None:
        task.progress = 95
        task.heartbeat = datetime.now()
        session.commit()

    return report
