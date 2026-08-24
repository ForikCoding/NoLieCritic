"""pytest 共享配置与测试对象构造 helper。

设计：引擎层函数大多接收内存对象（Review/Merchant/AuthenticityScore 等），
测试不连接真实数据库，直接构造内存对象。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# 确保项目根目录在 sys.path
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.models.models import (  # noqa: E402
    AnalysisReport,
    AuthenticityScore,
    CredibilityLevel,
    Merchant,
    Review,
)

# 模拟数据库主键递增（text_similarity 用 review.id 作 ngram_map 的 key）
_review_id_counter = 0


def make_merchant(name: str = "测试餐厅", **kw) -> Merchant:
    """构造商家（内存对象，不落库）。"""
    defaults = {
        "name": name,
        "business_area": "测试商圈",
        "address": "测试路 1 号",
        "avg_price": 80,
        "cuisine": "川菜",
        "platform_rating": 4.5,
        "listing_months": 24,
    }
    defaults.update(kw)
    return Merchant(**defaults)


def make_review(
    content: str = "菜品好吃，服务热情，环境干净",
    rating: float = 4.5,
    *,
    images: list | None = None,
    merchant_id: int = 1,
    **kw,
) -> Review:
    """构造评论（内存对象，不落库），自动分配唯一 id。"""
    global _review_id_counter
    _review_id_counter += 1
    defaults = {
        "id": _review_id_counter,
        "merchant_id": merchant_id,
        "content": content,
        "rating": rating,
        "images": images if images is not None else [{"bigUrl": "http://img"}],
        "is_suspected": False,
    }
    defaults.update(kw)
    return Review(**defaults)


def make_reviews() -> list[Review]:
    """构造一组带特征的测试评论（用于虚假识别/评分）。"""
    return [
        make_review("这家店真的绝了，闭眼冲，强烈推荐", 5.0, images=None),  # 模板化
        make_review("毛肚很脆，锅底麻辣，人均 80 很实惠", 5.0),             # 具体
        make_review("排队等位 40 分钟，上菜慢，服务一般", 2.0, images=None),  # 差评
        make_review("环境新中式，装修不错，位置在商场 3 楼", 4.0),           # 具体
    ]


def make_score(total: float = 70.0, **kw) -> AuthenticityScore:
    """构造评分（内存对象）。"""
    defaults = {
        "merchant_id": 1,
        "total_score": total,
        "dim_behavior": 80,
        "dim_content_quality": 80,
        "dim_time_distribution": 80,
        "dim_ratio": 80,
        "dim_repurchase": 80,
        "dim_listing_months": 80,
        "analyzed_count": 100,
        "filtered_count": 10,
        "conclusion": "基本可信",
    }
    defaults.update(kw)
    return AuthenticityScore(**defaults)


def make_report(**kw) -> AnalysisReport:
    """构造报告（内存对象）。"""
    defaults = {
        "merchant_id": 1,
        "dimensions": {
            "taste": {"mention_rate": 0.78, "keywords": ["红烧肉"]},
            "environment": {"mention_rate": 0.54, "keywords": ["新中式"]},
            "service": {"mention_rate": 0.65, "keywords": ["热情"]},
            "value": {"mention_rate": 0.31, "keywords": ["价格"]},
        },
        "positive_consensus": [{"text": "好吃", "mention_rate": 0.78}],
        "negative_consensus": [{"text": "等位久", "mention_rate": 0.52}],
        "controversy": [{"text": "价格", "mention_rate": 0.31}],
        "top_dishes": [{"name": "红烧肉", "praise": "软糯", "mention_rate": 0.78}],
        "keywords": {"taste": [{"word": "红烧肉", "mention_rate": 0.78}]},
    }
    defaults.update(kw)
    return AnalysisReport(**defaults)


@pytest.fixture
def sample_reviews() -> list[Review]:
    """标准测试评论集合。"""
    return make_reviews()
