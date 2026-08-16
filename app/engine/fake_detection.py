"""虚假评论识别：提取「文本 + 行为」双维特征并标记疑似评论。

对应详细设计文档 3.2 节。
"""
from __future__ import annotations

from app.models.models import Review

# 模板化套话（可配置/扩展）
_TEMPLATE_PATTERNS = ("这家店真的绝了", "闭眼冲", "强烈推荐", "宝藏店铺")


def _template_match(content: str | None) -> bool:
    """是否命中高频模板句式。"""
    if not content:
        return False
    return any(p in content for p in _TEMPLATE_PATTERNS)


def build_features(review: Review, reviews: list[Review]) -> dict:
    """提取单条评论特征，返回 features 字典。

    TODO（完整特征）:
      - text_similarity：与同店其他评论的最高/平均相似度（向量聚类）
      - time_cluster：与最近一条评论的时间间隔集中度
      - account_fresh：账号是否新/低活跃
      - has_proof：是否有消费凭证/复购信号
      - specific_terms：菜名/价格/时长/位置等实体命中数
    """
    content = review.content or ""
    rating = float(review.rating) if review.rating is not None else None
    return {
        "text_similarity": 0.0,  # TODO
        "template_match": _template_match(content),
        "content_length": len(content),
        "has_image": bool(review.images),
        "specific_terms": 0,  # TODO
        "rating_deviation": 0.0,  # TODO
        "time_cluster": 0.0,  # TODO
        "account_fresh": False,  # TODO
        "positive_only": rating is not None and rating >= 4,
        "has_proof": False,  # TODO
    }


def detect_fake(reviews: list[Review], *, threshold: float | None = None) -> int:
    """批量判定，回写 is_suspected / features，返回疑似虚假条数。

    规则层打分（权重见 LDD 3.2.3）：相似度 0.30 + 模板 0.20 + 过短 0.15
    + 无图好评 0.15 + 时间集中 0.20，得分 ≥ threshold 判定为疑似。
    """
    from app.core.config import get_settings

    threshold = threshold if threshold is not None else get_settings().suspect_threshold
    count = 0
    for review in reviews:
        features = build_features(review, reviews)
        review.features = features

        score = 0.0
        score += 0.30 if features["text_similarity"] > 0.85 else 0.0
        score += 0.20 if features["template_match"] else 0.0
        score += 0.15 if features["content_length"] < 5 else 0.0
        score += 0.15 if (not features["has_image"] and features["positive_only"]) else 0.0
        score += 0.20 if features["time_cluster"] > 0.8 else 0.0

        review.is_suspected = score >= threshold
        count += int(review.is_suspected)
    return count
