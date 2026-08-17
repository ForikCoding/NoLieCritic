"""虚假评论识别：单条评论特征 + 规则打分 + 用户级刷评论账号识别。

对应详细设计文档 3.2 节（含 3.2.9 用户级识别）。
"""
from __future__ import annotations

import re

from app.models.models import Review, User

# 模板化套话（可配置/扩展）
_TEMPLATE_PATTERNS = (
    "这家店真的绝了", "闭眼冲", "强烈推荐", "宝藏店铺", "不踩雷",
    "值得二刷", "冲冲冲", "天花板", "yyds", "绝绝子",
)

# 实体词（specific_terms 用）
_PRICE_RE = re.compile(r"¥|￥|\d+\s*元|人均|多少钱|性价比")
_TIME_RE = re.compile(r"分钟|小时|排队|等位|上菜|等餐")
_LOCATION_RE = re.compile(r"楼|层|店|号|路|商场|广场")
_DISH_WORDS = (
    "肉", "鱼", "汤", "火锅", "鸡", "鸭", "虾", "蟹", "面", "饭",
    "锅", "串", "烧烤", "奶茶", "甜品", "小吃", "牛排", "寿司",
)


# ---------------------------------------------------------------------------
# 特征提取
# ---------------------------------------------------------------------------

def _ngram_jaccard(a: str, b: str, n: int = 3) -> float:
    """字符 n-gram Jaccard 相似度（0~1）。"""
    if not a or not b or len(a) < n or len(b) < n:
        return 0.0
    sa = {a[i:i + n] for i in range(len(a) - n + 1)}
    sb = {b[i:i + n] for i in range(len(b) - n + 1)}
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _template_match(content: str | None) -> bool:
    """是否命中模板句式。"""
    if not content:
        return False
    return any(p in content for p in _TEMPLATE_PATTERNS)


def _specific_terms(content: str | None) -> int:
    """具体实体词命中数（价格/时长/位置/菜品四类，每命中一类 +1，范围 0~4）。"""
    if not content:
        return 0
    count = 0
    if _PRICE_RE.search(content):
        count += 1
    if _TIME_RE.search(content):
        count += 1
    if _LOCATION_RE.search(content):
        count += 1
    if any(w in content for w in _DISH_WORDS):
        count += 1
    return count


def _text_similarity(review: Review, reviews: list[Review], n: int = 3) -> float:
    """与同店其他评论的最大相似度（长度相近 ±30% 才比较，降低 O(n²) 开销）。"""
    content = review.content or ""
    if len(content) < n:
        return 0.0
    max_sim = 0.0
    for other in reviews:
        if other is review:
            continue
        oc = other.content or ""
        if not oc:
            continue
        if abs(len(content) - len(oc)) / max(len(content), 1) > 0.3:
            continue
        sim = _ngram_jaccard(content, oc, n)
        if sim > max_sim:
            max_sim = sim
    return max_sim


def build_features(review: Review, reviews: list[Review]) -> dict:
    """提取单条评论特征，返回 features 字典。"""
    content = review.content or ""
    rating = float(review.rating) if review.rating is not None else None
    return {
        "text_similarity": round(_text_similarity(review, reviews), 4),
        "template_match": _template_match(content),
        "specific_terms": _specific_terms(content),
        "content_length": len(content),
        "has_image": bool(review.images),
        "positive_only": rating is not None and rating >= 4,
        "rating": rating,
    }


def rule_score(features: dict, avg_rating: float | None = None) -> float:
    """规则层可疑分（0~1）。"""
    score = 0.0
    if features["text_similarity"] >= 0.80:
        score += 0.30
    if features["template_match"]:
        score += 0.15
    if features["specific_terms"] == 0:
        score += 0.10
    if features["rating"] is not None and avg_rating is not None:
        if features["rating"] >= 5.0 and (features["rating"] - avg_rating) > 1.0:
            score += 0.10
    if features["content_length"] < 10:
        score += 0.10
    if not features["has_image"] and features["positive_only"]:
        score += 0.05
    return max(0.0, min(1.0, score))


# ---------------------------------------------------------------------------
# 单条评论识别
# ---------------------------------------------------------------------------

def detect_fake(
    reviews: list[Review],
    *,
    threshold: float | None = None,
    fake_user_ids: set[int] | None = None,
) -> int:
    """单条评论识别：回写 features / suspect_score / is_suspected，返回疑似条数。

    fake_user_ids：刷评论账号的 user.id 集合（来自用户级识别），命中则可疑分 +0.20。
    """
    from app.core.config import get_settings

    threshold = threshold if threshold is not None else get_settings().suspect_threshold

    ratings = [float(r.rating) for r in reviews if r.rating is not None]
    avg_rating = sum(ratings) / len(ratings) if ratings else 0.0

    count = 0
    for review in reviews:
        features = build_features(review, reviews)
        review.features = features

        score = rule_score(features, avg_rating)
        if fake_user_ids and review.user_id in fake_user_ids:
            score += 0.20
        features["suspect_score"] = round(max(0.0, min(1.0, score)), 4)
        review.is_suspected = score >= threshold
        count += int(review.is_suspected)
    return count


# ---------------------------------------------------------------------------
# 用户级识别（3.2.9）
# ---------------------------------------------------------------------------

def _max_self_similarity(reviews: list[Review]) -> float:
    """用户自己评论间的最大相似度。"""
    contents = [r.content or "" for r in reviews if r.content]
    max_sim = 0.0
    for i in range(len(contents)):
        for j in range(i + 1, len(contents)):
            sim = _ngram_jaccard(contents[i], contents[j])
            if sim > max_sim:
                max_sim = sim
    return max_sim


def _template_ratio(reviews: list[Review]) -> float:
    """用户命中模板句式的评论占比。"""
    if not reviews:
        return 0.0
    return sum(1 for r in reviews if _template_match(r.content)) / len(reviews)


def _detect_abnormal(profile: dict) -> dict:
    """根据用户画像判定异常行为标记。"""
    review_count = profile.get("review_count", 0)
    positive_ratio = profile.get("positive_ratio", 0.0)
    merchant_count = profile.get("merchant_count", 0)
    return {
        "concentrated_rating": positive_ratio >= 0.9 and review_count >= 5,
        "template_text": profile.get("template_ratio", 0.0) >= 0.5,
        "high_self_similarity": profile.get("max_self_similarity", 0.0) >= 0.7,
        "new_account": review_count < 3,
        "cross_merchant_spam": merchant_count >= 3 and positive_ratio >= 0.9,
        "burst_review": False,  # 暂禁用（时间数据不可靠）
    }


def detect_fake_users(
    users: list[User],
    reviews_by_user: dict[int, list[Review]],
) -> int:
    """用户级识别：补充画像 + 异常判定 + 刷评论账号标记，返回刷评论账号数。"""
    count = 0
    for user in users:
        user_reviews = reviews_by_user.get(user.id, [])
        profile = dict(user.profile or {})

        # 补充画像（接入层未算的字段）
        profile["max_self_similarity"] = round(_max_self_similarity(user_reviews), 4)
        profile["template_ratio"] = round(_template_ratio(user_reviews), 4)
        user.profile = profile

        flags = _detect_abnormal(profile)
        user.abnormal_flags = flags
        user.is_fake_account = sum(1 for v in flags.values() if v) >= 2
        count += int(user.is_fake_account)
    return count
