"""语义分析：调用 LLM 抽取口味/环境/服务/性价比维度与关键词。

对应详细设计文档 3.4 节。

校验策略：LLM 必须返回合法的 keywords 结构（taste/environment/service/dish
四组均非空），否则视为无效输出。最多重试 3 次，3 次失败抛 BusinessError
（CODE_LLM_KEYWORD_FAILED），由前端展示失败原因，不再静默兜底。
"""
from __future__ import annotations

from app.core.errors import CODE_LLM_KEYWORD_FAILED, BusinessError
from app.core.llm import call_llm
from app.core.logging import get_logger
from app.models.models import Review

logger = get_logger("sentiment")

_SYSTEM_PROMPT = """你是一名餐饮评论分析专家。以下是一家餐厅的真实评论（已剔除疑似刷评）。
请从口味、环境、服务、性价比四个维度分析，并返回 JSON。

【输出格式硬约束】
1. 严格输出纯 JSON 文本，不要使用 markdown 代码块（不要 ```json 或 ```）。
2. 不要添加任何前缀说明、后缀解释、注释。
3. 直接从 { 开始，以 } 结束，输出合法可解析的 JSON。
4. 输出会被严格校验：缺失任何一组关键词、或某组为空数组，都视为无效输出并触发重试。

要求：
1. 每个维度给出：mention_rate（提及率，0-1 小数，保留两位）、sentiment（positive/negative/mixed）、keywords（列出该维度下的具体关键词，8-10 个）。
2. keywords 需覆盖评论中出现的具体内容：菜品名、食材、口味形容词、服务/环境细节等，越具体越好。
3. keywords 四个分组（taste / environment / service / dish）**每组都必须填 8-10 个具体词**，不得为空数组、不得为泛词（如"好吃""不错"）。
4. dish 组单独列出评论中提到的菜品名（如 红烧肉/毛肚/锅底/虾滑），8-10 个。
5. mention_rate 必须是「提及该维度的评论数 / 评论总数」，不得估算。
6. 只基于给定评论，不得编造评论中不存在的细节。

输出 JSON 结构：
{
  "dimensions": {
    "taste": {"mention_rate": 0.0, "sentiment": "", "keywords": []},
    "environment": {"mention_rate": 0.0, "sentiment": "", "keywords": []},
    "service": {"mention_rate": 0.0, "sentiment": "", "keywords": []},
    "value": {"mention_rate": 0.0, "sentiment": "", "keywords": []}
  },
  "keywords": {
    "taste": ["", "", "", "", "", "", "", ""],
    "environment": ["", "", "", "", "", "", "", ""],
    "service": ["", "", "", "", "", "", "", ""],
    "dish": ["", "", "", "", "", "", "", ""]
  }
}"""


# LLM 提炼时抽样条数 + 单条截断（本地模型输入过长会推理超时）
# 抽样 30→40 折中：覆盖更多词汇，输入量可控
_MAX_SAMPLE = 40
_MAX_COMMENT_CHARS = 60

# 必须返回的非空关键词分组（任一缺失或为空 → 视为无效输出）
_REQUIRED_KEYWORD_GROUPS = ("taste", "environment", "service", "dish")


# 第 2 次重试追加的约束：JSON 转义
_RETRY_SUFFIX_JSON = (
    "\n\n【重要】上一次的输出包含语法错误（如字符串内出现未转义引号）。"
    "请严格遵循 JSON 规范：所有字符串内的双引号必须用 \\\" 转义，或改用中文「」引号。"
    "text/praise/keywords 字段内不要包含任何英文双引号字符。"
)

# 第 3 次重试追加的约束：明确列出必须的四组关键词及数量
_RETRY_SUFFIX_KEYWORDS = (
    "\n\n【重要】上一次的输出 keywords 结构不符合要求（四组缺失或为空）。"
    f"必须严格按以下四组输出关键词，每组 8-10 个具体词（评论中真实出现的菜品/食材/形容词/细节）："
    f"\n- taste（口味相关，8-10 词）"
    f"\n- environment（环境相关，8-10 词）"
    f"\n- service（服务相关，8-10 词）"
    f"\n- dish（具体菜品名，8-10 词）"
    "\n任何一组为空数组、缺失字段，或仅含泛词（如「好吃」「不错」等），都将再次视为无效输出。"
)


def _summarize_result(result: object) -> str:
    """生成 LLM 返回结构的简要摘要，用于日志排查。"""
    if not isinstance(result, dict):
        return f"type={type(result).__name__} value={str(result)[:80]!r}"
    keywords = result.get("keywords")
    if not isinstance(keywords, dict):
        return f"keys={list(result.keys())} keywords=<missing or not dict>"
    parts = []
    for g in _REQUIRED_KEYWORD_GROUPS:
        items = keywords.get(g)
        if items is None:
            parts.append(f"{g}=<missing>")
        elif not isinstance(items, list):
            parts.append(f"{g}=<not list, {type(items).__name__}>")
        elif len(items) == 0:
            parts.append(f"{g}=<empty>")
        else:
            parts.append(f"{g}={len(items)}")
    return "keywords={" + ", ".join(parts) + "}"


def _validate_keywords(result: object) -> tuple[bool, str]:
    """校验 LLM 返回的 keywords 结构是否有效。

    Returns:
        (ok, reason) —— ok=False 时 reason 描述失败原因。
    """
    if not isinstance(result, dict):
        return False, f"返回不是 dict（实际类型={type(result).__name__}）"
    keywords = result.get("keywords")
    if not isinstance(keywords, dict):
        return False, "缺少 keywords 字段或 keywords 不是 dict"
    for g in _REQUIRED_KEYWORD_GROUPS:
        items = keywords.get(g)
        if items is None:
            return False, f"关键词分组 {g} 缺失"
        if not isinstance(items, list):
            return False, f"关键词分组 {g} 不是列表（实际类型={type(items).__name__}）"
        if len(items) == 0:
            return False, f"关键词分组 {g} 为空数组"
    return True, ""


def analyze_sentiment(reviews: list[Review]) -> dict:
    """返回 dimensions + keywords 结构。

    抽样 + 截断评论控制输入规模（本地模型推理慢），mention_rate 由模型基于抽样估算，
    精确提及率由 summary 模块的规则统计兜底。

    LLM 调用最多 3 次（含初始尝试）：
      - attempt 1：原 prompt
      - attempt 2：追加 JSON 转义约束
      - attempt 3：追加关键词分组硬约束
    3 次均未返回有效结构 → 抛 BusinessError(CODE_LLM_KEYWORD_FAILED)。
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

    # 三次重试分别追加不同等级的约束（避免重复使用同一条提示造成模型"卡住"）
    retry_suffixes = (None, _RETRY_SUFFIX_JSON, _RETRY_SUFFIX_KEYWORDS)
    last_error: Exception | None = None
    last_summary = "<no response>"

    for attempt, suffix in enumerate(retry_suffixes, start=1):
        user_prompt = user + (suffix or "")
        try:
            result = call_llm(_SYSTEM_PROMPT, user_prompt, json_mode=True)
        except Exception as exc:
            last_error = exc
            last_summary = f"调用异常 type={type(exc).__name__} msg={exc}"
            logger.warning(
                f"语义分析 LLM 调用失败(attempt={attempt}): "
                f"type={type(exc).__name__} msg={exc}"
            )
            continue

        # 记录每次返回的结构摘要，便于排查
        last_summary = _summarize_result(result)
        logger.info(
            f"语义分析 LLM 返回(attempt={attempt}): {last_summary}"
        )

        ok, reason = _validate_keywords(result)
        if ok:
            return result

        last_error = ValueError(reason)
        logger.warning(
            f"语义分析 LLM 返回结构无效(attempt={attempt}): reason={reason} "
            f"summary={last_summary}"
        )

    # 3 次都失败：抛业务错误（不再静默兜底高频词）
    logger.error(
        f"语义分析最终失败（已重试 3 次）: last_error={last_error} "
        f"last_summary={last_summary} sample_count={len(sampled)} "
        f"total_reviews={len(reviews)}"
    )
    raise BusinessError(
        CODE_LLM_KEYWORD_FAILED,
        "AI 关键词抽取失败：LLM 重试 3 次均未返回有效关键词结构（taste/environment/service/dish 四组必须非空）。"
        "请稍后重试或检查模型配置。",
    )
