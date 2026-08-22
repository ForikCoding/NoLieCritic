"""语义分析：调用 LLM 抽取口味/环境/服务/性价比维度与关键词。

对应详细设计文档 3.4 节。
"""
from __future__ import annotations

from app.core.llm import call_llm
from app.models.models import Review

_SYSTEM_PROMPT = """你是一名餐饮评论分析专家。以下是一家餐厅的真实评论（已剔除疑似刷评）。
请从口味、环境、服务、性价比四个维度分析，并返回 JSON（不要输出 JSON 以外的内容）。

要求：
1. 每个维度给出：mention_rate（提及率，0-1 小数，保留两位）、sentiment（positive/negative/mixed）、keywords（前 3 个关键词）。
2. mention_rate 必须是「提及该维度的评论数 / 评论总数」，不得估算。
3. 只基于给定评论，不得编造评论中不存在的细节。

输出 JSON 结构：
{
  "dimensions": {
    "taste": {"mention_rate": 0.0, "sentiment": "", "keywords": []},
    "environment": {"mention_rate": 0.0, "sentiment": "", "keywords": []},
    "service": {"mention_rate": 0.0, "sentiment": "", "keywords": []},
    "value": {"mention_rate": 0.0, "sentiment": "", "keywords": []}
  },
  "keywords": {"taste": [], "environment": [], "service": [], "dish": []}
}"""


# LLM 提炼时抽样条数 + 单条截断（本地模型输入过长会推理超时）
_MAX_SAMPLE = 30
_MAX_COMMENT_CHARS = 60


def analyze_sentiment(reviews: list[Review]) -> dict:
    """返回 dimensions + keywords 结构。

    抽样 + 截断评论控制输入规模（本地模型推理慢），mention_rate 由模型基于抽样估算，
    精确提及率由 summary 模块的规则统计兜底。
    """
    sampled = []
    for r in reviews:
        c = (r.content or "").strip()
        if not c:
            continue
        sampled.append(c[:_MAX_COMMENT_CHARS])
        if len(sampled) >= _MAX_SAMPLE:
            break

    text = "\n".join(f"- {c}" for c in sampled)
    user = f"评论（共 {len(reviews)} 条，抽样展示 {len(sampled)} 条）：\n{text}"
    try:
        result = call_llm(_SYSTEM_PROMPT, user, json_mode=True)
        assert isinstance(result, dict)
        return result
    except Exception:
        # LLM 失败时回退为空结构（不阻塞主流程）
        return {
            "dimensions": {
                "taste": {}, "environment": {}, "service": {}, "value": {},
            },
            "keywords": {"taste": [], "environment": [], "service": [], "dish": []},
        }
