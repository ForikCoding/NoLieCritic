"""摘要/共识：提炼好评/负面共识、争议点、高分菜品，组装分析报告。

对应详细设计文档 3.5 节。

设计：LLM 提炼共识文本（候选），规则统计提及率（精确可追溯），二者结合——
LLM 负责「从评论里看出有哪些值得说的点」，规则负责「精确统计每个数据点」。
"""
from __future__ import annotations

import json

from app.core.llm import call_llm
from app.core.logging import get_logger
from app.models.models import AnalysisReport, AuthenticityScore, Merchant, Review

logger = get_logger("summary")

# LLM 提炼时最多取多少条评论（避免本地模型输入过长导致推理超时）
_MAX_POS_SAMPLE = 6
_MAX_NEG_SAMPLE = 4
# 每条评论最多截取多少字符
_MAX_COMMENT_CHARS = 80

_SYSTEM_PROMPT = """你是一名餐饮口碑分析师。根据给定的真实评论（已剔除疑似刷评），提炼口碑共识。

【输出格式硬约束】
1. 严格输出纯 JSON 文本，不要使用 markdown 代码块（不要 ```json 或 ```）。
2. 不要添加任何前缀说明、后缀解释、注释。
3. 直接从 { 开始，以 } 结束，输出合法可解析的 JSON。

要求：
1. 从好评评论提炼 positive_consensus（真实好评共识，最多 4 条）。
2. 从差评评论提炼 negative_consensus（真实负面共识，最多 4 条）。
3. 提炼 controversy（好评与差评存在分歧的点，最多 2 条）。
4. 提炼 top_dishes（好评提及率最高的菜品，最多 5 道）。
5. 每条共识/菜品必须给出 1-3 个最核心的关键词（keywords），用于精确统计提及率。
6. 只基于给定评论，不得编造评论中不存在的细节。

输出 JSON 结构：
{
  "positive_consensus": [{"text": "红烧肉软糯入味", "keywords": ["红烧肉"]}],
  "negative_consensus": [{"text": "等位时间长", "keywords": ["等位", "排队"]}],
  "controversy": [{"text": "价格偏高", "keywords": ["价格", "贵"]}],
  "top_dishes": [{"name": "红烧肉", "praise": "软糯入味"}]
}"""


def _mention_rate(reviews: list[Review], keywords: list[str]) -> float:
    """规则统计：在给定评论中，命中任一关键词的评论占比（精确提及率）。"""
    if not reviews or not keywords:
        return 0.0
    hits = sum(
        1 for r in reviews if any(kw in (r.content or "") for kw in keywords)
    )
    return round(hits / len(reviews), 4)


def _count_hits(reviews: list[Review], keywords: list[str]) -> int:
    """统计 keywords 命中的评论数（用于 verified_count，UI 展示"由 N 条评论支持"）。"""
    kws = [k for k in (keywords or []) if k]
    if not reviews or not kws:
        return 0
    return sum(1 for r in reviews if any(kw in (r.content or "") for kw in kws))


def _sample(reviews: list[Review], limit: int) -> list[str]:
    """抽样评论内容（最多 limit 条，每条截断），用于 LLM 提炼。"""
    result = []
    for r in reviews:
        c = (r.content or "").strip()
        if not c:
            continue
        result.append(c[:_MAX_COMMENT_CHARS])
        if len(result) >= limit:
            break
    return result


def _extract_consensus(
    pos_reviews: list[Review],
    neg_reviews: list[Review],
    all_reviews: list[Review],
) -> dict:
    """LLM 提炼共识 + 规则统计提及率，返回 consensus 结构。

    JSON 解析失败时自动重试一次（追加更强约束的提示词），仍失败则返回空结构。
    """
    pos_text = "\n".join(f"- {c}" for c in _sample(pos_reviews, _MAX_POS_SAMPLE))
    neg_text = "\n".join(f"- {c}" for c in _sample(neg_reviews, _MAX_NEG_SAMPLE))
    user = (
        f"【好评评论（{len(pos_reviews)} 条，抽样展示前 {_MAX_POS_SAMPLE} 条）】\n{pos_text}\n\n"
        f"【差评评论（{len(neg_reviews)} 条，抽样展示前 {_MAX_NEG_SAMPLE} 条）】\n{neg_text}"
    )
    # 加强提示词（用于重试时）：明确告诉 LLM 上一次失败，要求只输出 ASCII-safe JSON
    _RETRY_SUFFIX = (
        "\n\n【重要】上一次的输出包含语法错误（如字符串内出现未转义引号）。"
        "请严格遵循 JSON 规范：所有字符串内的双引号必须用 \\\" 转义，或改用中文「」引号。"
        "text/praise 字段内不要包含任何英文双引号字符。"
    )

    last_error: Exception | None = None
    result = None
    for attempt in (1, 2):
        try:
            user_prompt = user + (_RETRY_SUFFIX if attempt == 2 else "")
            result = call_llm(_SYSTEM_PROMPT, user_prompt, json_mode=True)
            assert isinstance(result, dict)
            logger.info(
                f"共识提炼 LLM 返回(attempt={attempt}): "
                f"positive={len(result.get('positive_consensus') or [])} "
                f"negative={len(result.get('negative_consensus') or [])} "
                f"controversy={len(result.get('controversy') or [])} "
                f"top_dishes={len(result.get('top_dishes') or [])} "
                f"pos_reviews={len(pos_reviews)} neg_reviews={len(neg_reviews)}"
            )
            break
        except Exception as exc:
            last_error = exc
            logger.warning(
                f"共识提炼 LLM 调用失败(attempt={attempt}): "
                f"type={type(exc).__name__} msg={exc}"
            )
            if attempt == 2:
                break

    if result is None:
        # 两次都失败，回退为空报告（不阻塞主流程）
        logger.error(
            f"共识提炼最终失败（已重试 1 次）: type={type(last_error).__name__} "
            f"msg={last_error} pos_reviews={len(pos_reviews)} neg_reviews={len(neg_reviews)} "
            f"all_reviews={len(all_reviews)}"
        )
        return {
            "positive_consensus": [],
            "negative_consensus": [],
            "controversy": [],
            "top_dishes": [],
        }

    positive = []
    for item in (result.get("positive_consensus") or [])[:4]:
        kws = item.get("keywords") or []
        positive.append({
            "text": item.get("text"),
            "keywords": kws,
            "mention_rate": _mention_rate(pos_reviews, kws),
            "verified_count": _count_hits(pos_reviews, kws),
            "dimension": "positive",
        })
    # 按提及率降序排序（百分百高的在最上面）
    positive.sort(key=lambda x: x.get("mention_rate") or 0.0, reverse=True)

    negative = []
    for item in (result.get("negative_consensus") or [])[:4]:
        kws = item.get("keywords") or []
        negative.append({
            "text": item.get("text"),
            "keywords": kws,
            "mention_rate": _mention_rate(neg_reviews, kws),
            # 关键：用 neg_reviews 算 verified_count，避免被好评稀释
            "verified_count": _count_hits(neg_reviews, kws),
            "dimension": "negative",
        })
    negative.sort(key=lambda x: x.get("mention_rate") or 0.0, reverse=True)

    controversy = []
    for item in (result.get("controversy") or [])[:2]:
        kws = item.get("keywords") or []
        controversy.append({
            "text": item.get("text"),
            "keywords": kws,
            "mention_rate": _mention_rate(all_reviews, kws),
            "verified_count": _count_hits(all_reviews, kws),
        })
    controversy.sort(key=lambda x: x.get("mention_rate") or 0.0, reverse=True)

    top_dishes = []
    for item in (result.get("top_dishes") or [])[:5]:
        name = item.get("name")
        top_dishes.append({
            "name": name,
            "praise": item.get("praise"),
            "mention_rate": _mention_rate(pos_reviews, [name] if name else []),
            # 菜品任何评论提到都算支持
            "verified_count": _count_hits(all_reviews, [name] if name else []),
        })
    top_dishes.sort(key=lambda x: x.get("mention_rate") or 0.0, reverse=True)

    return {
        "positive_consensus": positive,
        "negative_consensus": negative,
        "controversy": controversy,
        "top_dishes": top_dishes,
    }


def build_report(
    merchant: Merchant,
    score: AuthenticityScore,
    sentiment: dict,
    real_reviews: list[Review] | None = None,
) -> AnalysisReport:
    """组装分析报告（未提交）。

    调用方需先 flush score 使其有 id。real_reviews 为剔除疑似虚假后的真实评论，
    用于共识提炼与提及率统计（LLM 只做提炼，提及率全部规则统计保证精确）。
    """
    consensus = {"positive_consensus": [], "negative_consensus": [], "controversy": [], "top_dishes": []}
    if real_reviews:
        pos_reviews = [r for r in real_reviews if r.rating is not None and float(r.rating) >= 4]
        neg_reviews = [r for r in real_reviews if r.rating is not None and float(r.rating) < 4]
        consensus = _extract_consensus(pos_reviews, neg_reviews, real_reviews)

    return AnalysisReport(
        merchant_id=merchant.id,
        score_id=score.id,
        dimensions=sentiment.get("dimensions"),
        keywords=sentiment.get("keywords"),
        positive_consensus=consensus["positive_consensus"],
        negative_consensus=consensus["negative_consensus"],
        controversy=consensus["controversy"],
        top_dishes=consensus["top_dishes"],
    )
