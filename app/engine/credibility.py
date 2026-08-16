"""可信度标识：单条评论三档分级 HIGH/MEDIUM/LOW。

对应详细设计文档 3.6 节。
"""
from __future__ import annotations

from app.models.models import CredibilityLevel, Review


def label(review: Review) -> CredibilityLevel:
    """根据 features 判定可信度等级并回写。

    - LOW：疑似刷评 / 模板化 / 高相似度
    - HIGH：有消费凭证 + 内容具体 + 含图 + 账号正常
    - MEDIUM：其余
    """
    f = review.features or {}
    if review.is_suspected or f.get("template_match") or f.get("text_similarity", 0) > 0.85:
        level = CredibilityLevel.LOW
    elif (
        f.get("has_proof")
        and f.get("has_image")
        and f.get("specific_terms", 0) >= 2
        and not f.get("account_fresh")
    ):
        level = CredibilityLevel.HIGH
    else:
        level = CredibilityLevel.MEDIUM

    review.credibility_level = level
    return level


def label_all(reviews: list[Review]) -> None:
    """批量标注可信度。"""
    for review in reviews:
        label(review)
