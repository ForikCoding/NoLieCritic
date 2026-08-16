"""标题/封面/标签生成辅助。"""
from __future__ import annotations

from app.models.models import AnalysisReport

# 固定话题标签（菜系标签由报告动态拼接）
_BASE_HASHTAGS = ["#探店", "#真食评", "#真实测评"]


def generate_title(report: AnalysisReport, note_type: str, style: str) -> dict:
    """生成主标题 + 备选标题。

    TODO: 调用 LLM 生成（可复用 note.generate_note 统一生成，此函数供单独调优）。
    """
    return {"title": "", "titles_alt": []}


def build_hashtags(report: AnalysisReport) -> list[str]:
    """话题标签（含菜系标签，如 #湘菜/#川菜/#火锅）。

    TODO: 从报告关键词/商家菜系提取菜系标签。
    """
    return list(_BASE_HASHTAGS)
