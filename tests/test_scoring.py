"""真实性评分模块测试（3.3）。"""
from __future__ import annotations

from app.engine.fake_detection import detect_fake
from app.engine.scoring import score_merchant
from tests.conftest import make_merchant, make_review, make_reviews


class TestScoreMerchant:
    def test_score_in_range(self):
        """总分应在 0-100 且各维度 ≤100（防止超上限 bug）。"""
        reviews = make_reviews()
        detect_fake(reviews, threshold=0.15)  # 标记部分疑似
        merchant = make_merchant()
        score = score_merchant(merchant, reviews)

        assert 0 <= float(score.total_score) <= 100
        for dim in (score.dim_behavior, score.dim_content_quality,
                    score.dim_time_distribution, score.dim_ratio,
                    score.dim_repurchase, score.dim_listing_months):
            assert dim is None or 0 <= float(dim) <= 100

    def test_quality_never_exceeds_100(self):
        """内容质量分不应超过 100（回归：specific_terms 曾导致 107）。"""
        reviews = make_reviews()
        detect_fake(reviews, threshold=0.15)
        score = score_merchant(make_merchant(), reviews)
        assert float(score.dim_content_quality) <= 100

    def test_conclusion_mapping(self):
        """高分场景结论不应是「谨慎推荐」（复购/收录维度受限下仍能区分）。"""
        merchant = make_merchant(listing_months=60)  # 收录时长满分
        # 构造内容具体、含图、评分 5 且互不相似的评论（避免相似度拉低行为维度）
        high_reviews = [
            make_review("这家店味道很赞，毛肚和牛肉都新鲜，锅底香浓，人均八十很划算，环境舒服，值得推荐", rating=5.0),
            make_review("服务员特别热情，上菜速度很快，装修有格调，位置在商场三楼，等位大约四十分钟", rating=5.0),
            make_review("辣度刚好，菜品分量足，价格实惠性价比高，是家值得二刷的店，整体体验不错", rating=5.0),
        ]
        detect_fake(high_reviews, threshold=0.99)
        high_score = score_merchant(merchant, high_reviews)
        assert high_score.conclusion in ("可信度高", "基本可信")

    def test_analyzed_and_filtered_counts(self):
        """analyzed_count = 总评论数，filtered_count = 剔除疑似数。"""
        reviews = make_reviews()
        detect_fake(reviews, threshold=0.15)
        score = score_merchant(make_merchant(), reviews)
        assert score.analyzed_count == len(reviews)
        assert score.filtered_count == sum(1 for r in reviews if r.is_suspected)

    def test_weights_present(self):
        score = score_merchant(make_merchant(), make_reviews())
        assert "behavior" in score.weights
        assert score.weights["behavior"] == 0.25
