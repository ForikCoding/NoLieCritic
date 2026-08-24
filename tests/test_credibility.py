"""可信度标识模块测试（3.6）。"""
from __future__ import annotations

from app.engine.credibility import label
from app.engine.fake_detection import build_features
from app.models.models import CredibilityLevel
from tests.conftest import make_review, make_reviews


def _label(r, reviews=None):
    """构造特征并回写 review.features（模拟 detect_fake 后），再判定可信度。"""
    r.features = build_features(r, reviews or [r])
    return label(r)


class TestLabel:
    def test_high_when_specific_with_image(self):
        """内容具体 + 含图 → HIGH。"""
        r = make_review("人均 80，毛肚很脆，在商场 3 楼，排队 40 分钟")
        assert _label(r) == CredibilityLevel.HIGH

    def test_low_when_template(self):
        """模板化/疑似刷评 → LOW。"""
        r = make_review("这家店真的绝了，闭眼冲")
        assert _label(r) == CredibilityLevel.LOW

    def test_low_when_high_similarity(self):
        """高相似度 → LOW。"""
        r1 = make_review("这家店真的绝了闭眼冲强烈推荐")
        r2 = make_review("这家店真的绝了闭眼冲强烈推荐")
        assert _label(r1, [r1, r2]) == CredibilityLevel.LOW

    def test_medium_otherwise(self):
        """其余（无图或不够具体）→ MEDIUM。"""
        r = make_review("还不错", rating=4.0, images=None)
        assert _label(r) == CredibilityLevel.MEDIUM

    def test_all_reviews_labeled(self):
        reviews = make_reviews()
        for r in reviews:
            _label(r, reviews)
            assert r.credibility_level in (
                CredibilityLevel.HIGH, CredibilityLevel.MEDIUM, CredibilityLevel.LOW
            )
