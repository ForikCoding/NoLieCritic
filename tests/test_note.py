"""笔记生成模块测试（3.7）：分页组装 + 数据一致性。"""
from __future__ import annotations

from app.generator.note import NoteOptions, _build_pages
from tests.conftest import make_merchant, make_report, make_score


class TestBuildPages:
    def test_four_pages_for_grass(self):
        """种草笔记应有 4 页。"""
        report = make_report()
        pages = _build_pages(report, make_score(), make_merchant(), "测试标题",
                             NoteOptions(note_type="种草"))
        assert len(pages) == 4
        assert [p["page"] for p in pages] == [1, 2, 3, 4]

    def test_three_pages_for_avoid(self):
        """避雷笔记无第 4 页（高分菜品页）。"""
        report = make_report()
        pages = _build_pages(report, make_score(), make_merchant(), "标题",
                             NoteOptions(note_type="避雷"))
        assert len(pages) == 3

    def test_cover_contains_prd_sections(self):
        """封面含 PRD 要求：一句话结论/数据卡/分维度口碑/负面共识/争议点。"""
        report = make_report()
        cover = _build_pages(report, make_score(), make_merchant(), "标题",
                             NoteOptions(note_type="种草"))[0]["content"]
        assert "title" in cover
        assert "conclusion_text" in cover          # 💡 一句话结论
        assert "score_card" in cover               # 📊 数据卡
        assert cover["score_card"]["score"] == 70.0
        assert cover["score_card"]["analyzed"] == 100
        assert cover["score_card"]["filtered"] == 10
        assert "breakdown" in cover["score_card"]  # 🔍 评分拆解
        assert len(cover["dimensions"]) == 4       # 🍜🛋️🤝💰 分维度
        assert cover["negative_consensus"]          # 👎 负面共识
        assert cover["controversy"]                 # ⚠️ 争议点

    def test_heatmap_has_mention_rate(self):
        """热力图关键词带提及率。"""
        report = make_report()
        pages = _build_pages(report, make_score(), make_merchant(), "标题",
                             NoteOptions(note_type="种草"))
        heatmap = pages[1]["content"]
        assert "红烧肉" in str(heatmap)
        assert "mention_rate" in str(heatmap)

    def test_merchant_page(self):
        """第 3 页店铺信息含店名/地址/人均。"""
        report = make_report()
        pages = _build_pages(report, make_score(), make_merchant(), "标题",
                             NoteOptions(note_type="种草"))
        content = pages[2]["content"]
        assert content["name"] == "测试餐厅"
        assert content["address"] == "测试路 1 号"


class TestDataConsistency:
    """核心验收点：笔记数字与报告一致，不编造。"""

    def test_cover_numbers_match_report(self):
        """封面数据卡的评分/样本量/剔除数必须与报告评分一致。"""
        score = make_score(total=92.5, analyzed_count=847, filtered_count=231)
        report = make_report()
        cover = _build_pages(report, score, make_merchant(), "标题",
                             NoteOptions(note_type="种草"))[0]["content"]
        sc = cover["score_card"]
        assert sc["score"] == 92.5
        assert sc["analyzed"] == 847
        assert sc["filtered"] == 231

    def test_negative_consensus_mentions_match(self):
        """封面负面共识提及率与报告一致。"""
        report = make_report(
            negative_consensus=[{"text": "等位久", "mention_rate": 0.52}]
        )
        cover = _build_pages(report, make_score(), make_merchant(), "标题",
                             NoteOptions(note_type="种草"))[0]["content"]
        assert cover["negative_consensus"][0]["mention_rate"] == 0.52

    def test_dimensions_mention_rates_match(self):
        """分维度口碑提及率与报告 dimensions 一致。"""
        report = make_report()  # taste mention_rate=0.78
        cover = _build_pages(report, make_score(), make_merchant(), "标题",
                             NoteOptions(note_type="种草"))[0]["content"]
        taste = next(d for d in cover["dimensions"] if d["key"] == "taste")
        assert taste["mention_rate"] == 0.78
