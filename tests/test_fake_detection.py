"""虚假评论识别模块测试（3.2）。"""
from __future__ import annotations

import pytest

from app.engine.fake_detection import (
    _detect_abnormal,
    _max_self_similarity,
    _ngram_jaccard,
    _specific_terms,
    _template_match,
    build_features,
    detect_fake,
    detect_fake_users,
    rule_score,
)
from app.services.analyzer import _word_rates
from app.models.models import User
from tests.conftest import make_review, make_reviews


class TestNgram:
    def test_identical_texts_high_similarity(self):
        assert _ngram_jaccard("红烧肉好吃", "红烧肉好吃") > 0.9

    def test_different_texts_low_similarity(self):
        assert _ngram_jaccard("红烧肉好吃", "排队很久很差") < 0.3

    def test_short_text_zero(self):
        assert _ngram_jaccard("短", "红烧肉") == 0.0


class TestTemplateMatch:
    def test_hit_template(self):
        assert _template_match("这家店真的绝了，闭眼冲") is True

    def test_no_template(self):
        assert _template_match("毛肚很脆，锅底麻辣") is False


class TestSpecificTerms:
    def test_count_entities(self):
        # 价格+时长+位置 → 3 类
        assert _specific_terms("人均 80，排队 40 分钟，在商场 3 楼") >= 3

    def test_no_entity(self):
        assert _specific_terms("很好吃") == 0


class TestBuildFeatures:
    def test_feature_keys(self):
        reviews = make_reviews()
        f = build_features(reviews[0], reviews)
        for key in ("text_similarity", "template_match", "specific_terms",
                    "content_length", "has_image", "positive_only", "rating"):
            assert key in f

    def test_template_detected(self):
        reviews = make_reviews()
        f = build_features(reviews[0], reviews)
        assert f["template_match"] is True


class TestRuleScore:
    def test_template_raises_score(self):
        f = {"text_similarity": 0.0, "template_match": True, "specific_terms": 0,
             "content_length": 50, "has_image": False, "positive_only": True, "rating": 5.0}
        assert rule_score(f, avg_rating=4.0) >= 0.15

    def test_high_similarity_raises_score(self):
        f = {"text_similarity": 0.9, "template_match": False, "specific_terms": 2,
             "content_length": 100, "has_image": True, "positive_only": True, "rating": 5.0}
        assert rule_score(f, avg_rating=4.0) >= 0.30

    def test_normal_review_low_score(self):
        f = {"text_similarity": 0.0, "template_match": False, "specific_terms": 3,
             "content_length": 100, "has_image": True, "positive_only": True, "rating": 4.5}
        assert rule_score(f, avg_rating=4.0) < 0.30


class TestDetectFake:
    def test_marks_suspected(self):
        reviews = make_reviews()
        count = detect_fake(reviews, threshold=0.15)  # 低阈值便于触发
        # 模板化评论应被标记
        assert reviews[0].is_suspected is True
        assert "suspect_score" in reviews[0].features

    def test_high_threshold_no_fake(self):
        reviews = make_reviews()
        detect_fake(reviews, threshold=0.99)
        assert all(not r.is_suspected for r in reviews)


class TestWordRates:
    def test_mention_rate(self):
        reviews = [
            make_review("红烧肉好吃"),
            make_review("毛肚脆"),
            make_review("红烧肉软糯"),
        ]
        rates = _word_rates(reviews, ["红烧肉", "毛肚"])
        by_word = {r["word"]: r["mention_rate"] for r in rates}
        assert by_word["红烧肉"] == pytest.approx(2 / 3, abs=0.01)
        assert by_word["毛肚"] == pytest.approx(1 / 3, abs=0.01)


class TestMaxSelfSimilarity:
    def test_identical_user_reviews(self):
        reviews = [make_review("这家店好吃"), make_review("这家店好吃")]
        assert _max_self_similarity(reviews) > 0.9

    def test_different_user_reviews(self):
        reviews = [make_review("好吃"), make_review("排队很久")]
        assert _max_self_similarity(reviews) < 0.5


class TestDetectAbnormal:
    def test_concentrated_rating(self):
        profile = {"review_count": 10, "positive_ratio": 1.0, "merchant_count": 1}
        flags = _detect_abnormal(profile)
        assert flags["concentrated_rating"] is True

    def test_new_account_by_level(self):
        flags = _detect_abnormal({}, user_level=1)
        assert flags["new_account"] is True

    def test_level_missing_not_new(self):
        flags = _detect_abnormal({}, user_level=None)
        assert flags["new_account"] is False


class TestDetectFakeUsers:
    def test_fake_user_flagged(self):
        user = User(external_id="u1", nickname="刷评号")
        # 异常：跨店刷好评（2 家店 + 全好评）
        profile = {"review_count": 6, "positive_ratio": 1.0, "merchant_count": 3,
                   "template_ratio": 0.0, "max_self_similarity": 0.0}
        user.profile = profile
        count = detect_fake_users([user], {})
        assert user.is_fake_account is True
        assert count == 1
