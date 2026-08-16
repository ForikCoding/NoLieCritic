"""真实性评分：6 维加权求和（0-100）。

对应详细设计文档 3.3 节。维度得分越高越「正常/可信」。
"""
from __future__ import annotations

from decimal import Decimal

from app.core.config import get_settings
from app.models.models import AuthenticityScore, Merchant, Review


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def _avg(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def score_merchant(merchant: Merchant, reviews: list[Review]) -> AuthenticityScore:
    """计算真实性评分，返回未提交的 AuthenticityScore 实例。

    TODO: 完善各维度统计口径——相似度、时间爆发度、差评率基准、复购凭证，
          当前为规则版骨架实现，字段缺省时按 0 处理。
    """
    settings = get_settings()
    real = [r for r in reviews if not r.is_suspected]
    pos = [r for r in real if r.rating is not None and float(r.rating) >= 4]

    similarities = [float((r.features or {}).get("text_similarity", 0.0)) for r in reviews]
    bursts = [float((r.features or {}).get("time_cluster", 0.0)) for r in reviews]

    # 1. 评论者行为异常度（越高越正常）
    behavior = _clamp(100 - (_avg(similarities) * 60 + _avg(bursts) * 40))

    # 2. 评论内容质量
    quality = _avg([
        float((r.features or {}).get("specific_terms", 0)) * 20
        + (20 if (r.features or {}).get("has_image") else 0)
        + _clamp((r.features or {}).get("content_length", 0) / 100) * 60
        for r in real
    ])

    # 3. 时间分布合理性
    time_dist = _clamp(100 - _avg(bursts) * 100)

    # 4. 差评与好评比例（经验差评率 ~15% 为正常）
    neg = [r for r in real if r.rating is not None and float(r.rating) < 3]
    neg_rate = len(neg) / len(real) if real else 0.0
    ratio = _clamp(100 - abs(neg_rate - 0.15) / 0.3 * 100)

    # 5. 用户复购关联
    with_proof = [r for r in real if (r.features or {}).get("has_proof")]
    repurchase = _clamp(len(with_proof) / len(real) * 100) if real else 0.0

    # 6. 收录时长（36 个月封顶）
    listing = _clamp((merchant.listing_months or 0) / 36 * 100)

    w = settings.score_weights
    total = (
        w["behavior"] * behavior
        + w["content_quality"] * quality
        + w["time_distribution"] * time_dist
        + w["ratio"] * ratio
        + w["repurchase"] * repurchase
        + w["listing_months"] * listing
    )

    conclusion = "可信度高" if total >= 80 else ("基本可信" if total >= 60 else "谨慎推荐")

    return AuthenticityScore(
        merchant_id=merchant.id,
        total_score=Decimal(str(round(total, 2))),
        dim_behavior=Decimal(str(round(behavior, 2))),
        dim_content_quality=Decimal(str(round(quality, 2))),
        dim_time_distribution=Decimal(str(round(time_dist, 2))),
        dim_ratio=Decimal(str(round(ratio, 2))),
        dim_repurchase=Decimal(str(round(repurchase, 2))),
        dim_listing_months=Decimal(str(round(listing, 2))),
        weights=w,
        analyzed_count=len(reviews),
        filtered_count=len(reviews) - len(real),
        conclusion=conclusion,
    )
