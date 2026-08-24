"""笔记生成：小红书笔记（标题/正文/4页分页/标签）。

对应详细设计文档 3.7 节。

设计：**分页由规则从报告数据组装**（保证数据可追溯 + 减少本地 LLM 负担），
LLM 只负责生成文案部分（标题/正文/标签/封面建议/发布建议）。
硬约束：所有数字直接引用报告，禁止编造。
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from app.core.llm import call_llm
from app.core.logging import get_logger
from app.models.models import AnalysisReport, AuthenticityScore, Merchant, Note

logger = get_logger("note")

# 笔记类型 → 结论语气提示
_NOTE_TYPE_HINT = {
    "种草": "突出推荐、可信、值得去，语气积极种草",
    "避雷": "突出风险、谨慎、不值得，语气警示避雷",
    "中立": "客观呈现优缺点，不吹不黑，语气中立",
    "对比": "两家店数据对比，给出选店建议",
}


@dataclass
class NoteOptions:
    note_type: str = "种草"   # 种草/避雷/中立/对比
    style: str = "口语化"      # 口语化/文艺/简短直接
    length: str = "长篇"       # 短篇/长篇


_SYSTEM_PROMPT = """你是一名小红书爆款笔记写手。根据下面的真探分析报告，生成一篇{note_type}笔记。

【数据引用硬约束（必须遵守）】
1. 所有数字（真实性评分、样本量、剔除疑似评论数、各维度提及率、共识提及率）
   必须与分析报告完全一致，禁止改写、夸大或编造。
2. 禁止编造报告中不存在的评论原文、菜品、价格、地址。
3. 每个数据点附带统计口径（如「847 条评论中提及率 78%」）。

【输出格式硬约束】
1. 严格输出纯 JSON 文本，不要使用 markdown 代码块（不要 ```json 或 ```）。
2. 不要添加任何前缀说明、后缀解释、注释。
3. 直接从 {{ 开始，以 }} 结束，输出合法可解析的 JSON。

【笔记语气】{note_hint}
【风格】{style}　【篇幅】{length}

【输出要求】极其精炼，总输出 150 字以内：
- title：15 字内爆款标题（带 emoji）
- titles_alt：仅 1 个备选
- body：50-80 字正文（简短口语化，引用评分/提及率等真实数据，结尾互动）
- hashtags：3-5 个

输出 JSON（不要输出其他内容）：
{{
  "title": "",
  "titles_alt": [],
  "body": "",
  "hashtags": []
}}"""


def _build_pages(
    report: AnalysisReport,
    score: AuthenticityScore | None,
    merchant: Merchant | None,
    title: str,
    opts: NoteOptions,
) -> list[dict]:
    """规则组装 4 页分页（数据全部来自报告/评分，可追溯）。"""
    # 第 1 页：封面 + 数据卡
    breakdown = None
    if score:
        breakdown = [
            {"name": "评论者行为异常度", "weight": 0.25, "score": float(score.dim_behavior or 0)},
            {"name": "评论内容质量", "weight": 0.25, "score": float(score.dim_content_quality or 0)},
            {"name": "时间分布合理性", "weight": 0.15, "score": float(score.dim_time_distribution or 0)},
            {"name": "差评与好评比例", "weight": 0.15, "score": float(score.dim_ratio or 0)},
            {"name": "用户复购关联", "weight": 0.10, "score": float(score.dim_repurchase or 0)},
            {"name": "收录时长", "weight": 0.10, "score": float(score.dim_listing_months or 0)},
        ]
    # 一句话结论（基于评分 + 负面共识生成，PRD 示例「💡 一句话结论」）
    conclusion_text = None
    if score:
        conclusion_text = f"好评真实度 {float(score.total_score):.0f} 分"
        if score.conclusion == "可信度高":
            conclusion_text += "，可以放心冲"
        elif score.conclusion == "基本可信":
            conclusion_text += "，整体不错、个别方面注意"
        else:
            conclusion_text += "，谨慎参考"

    # 分维度口碑（口味/环境/服务/性价比提及率，PRD 示例）
    dims = []
    dim_map = {
        "taste": ("口味", "🍜"),
        "environment": ("环境", "🛋️"),
        "service": ("服务", "🤝"),
        "value": ("性价比", "💰"),
    }
    report_dims = report.dimensions or {}
    for key, (label, emoji) in dim_map.items():
        d = report_dims.get(key) or {}
        if d.get("mention_rate") is not None:
            dims.append({
                "key": key,
                "label": label,
                "emoji": emoji,
                "mention_rate": d["mention_rate"],
                "keywords": (d.get("keywords") or [])[:3],
            })

    pages = [
        {
            "page": 1,
            "type": "cover",
            "content": {
                "title": title,
                "conclusion": score.conclusion if score else None,
                "conclusion_text": conclusion_text,     # 💡 一句话结论
                "score_card": {                          # 📊 真食评数据卡
                    "score": float(score.total_score) if score else None,
                    "analyzed": score.analyzed_count if score else None,
                    "filtered": score.filtered_count if score else None,
                    "breakdown": breakdown,              # 🔍 评分拆解
                },
                "dimensions": dims,                      # 分维度口碑（口味/环境/服务/性价比）
                "positive_consensus": report.positive_consensus or [],  # 👍 真实好评共识
                "negative_consensus": report.negative_consensus or [],  # 👎 负面共识
                "controversy": report.controversy or [],               # ⚠️ 争议点
            },
        }
    ]

    # 第 2 页：评论关键字热力图（来自报告 keywords）
    pages.append({
        "page": 2,
        "type": "heatmap",
        "content": report.keywords or {},
    })

    # 第 3 页：店铺信息
    pages.append({
        "page": 3,
        "type": "merchant",
        "content": {
            "name": merchant.name if merchant else None,
            "business_area": merchant.business_area if merchant else None,
            "address": merchant.address if merchant else None,
            "avg_price": float(merchant.avg_price) if merchant and merchant.avg_price else None,
            "wait_time": merchant.wait_time if merchant else None,
        },
    })

    # 第 4 页：高分菜品（仅种草笔记）
    if opts.note_type == "种草":
        pages.append({
            "page": 4,
            "type": "top_dishes",
            "content": report.top_dishes or [],
        })

    return pages


def generate_note(
    report: AnalysisReport,
    score: AuthenticityScore | None = None,
    merchant: Merchant | None = None,
    opts: NoteOptions | None = None,
) -> Note:
    """生成笔记（未提交）。"""
    opts = opts or NoteOptions()
    note_hint = _NOTE_TYPE_HINT.get(opts.note_type, "")

    # 组装传给 LLM 的完整报告数据（评分 + 报告）
    report_dict = {
        "merchant_name": merchant.name if merchant else None,
        "score": {
            "total": float(score.total_score) if score else None,
            "conclusion": score.conclusion if score else None,
            "analyzed": score.analyzed_count if score else None,
            "filtered": score.filtered_count if score else None,
        } if score else None,
        "dimensions": report.dimensions,
        "positive_consensus": report.positive_consensus,
        "negative_consensus": report.negative_consensus,
        "controversy": report.controversy,
        "top_dishes": report.top_dishes,
    }

    system = _SYSTEM_PROMPT.format(
        note_type=opts.note_type, note_hint=note_hint, style=opts.style, length=opts.length
    )
    user = f"【分析报告】\n{json.dumps(report_dict, ensure_ascii=False)}"

    # LLM 生成文案（标题/正文/标签/封面/发布建议）
    try:
        result = call_llm(system, user, json_mode=True)
        assert isinstance(result, dict)
        logger.info(
            f"笔记文案 LLM 返回: keys={list(result.keys())} "
            f"title_len={len(result.get('title') or '')} body_len={len(result.get('body') or '')} "
            f"hashtags_count={len(result.get('hashtags') or [])}"
        )
    except Exception as exc:
        # LLM 失败时回退为空字典，由规则层兜底标题/封面，body/hashtags 留空
        logger.error(
            f"笔记文案 LLM 调用失败: type={type(exc).__name__} msg={exc} "
            f"note_type={opts.note_type} report_id={report.id}"
        )
        result = {}

    title = (result.get("title") or f"{merchant.name} 探店" if merchant else "探店")
    body = result.get("body")
    hashtags = result.get("hashtags") or []

    # 规则组装分页（用 LLM 标题 + 报告数据）
    pages = _build_pages(report, score, merchant, title, opts)

    return Note(
        report_id=report.id,
        note_type=opts.note_type,
        style=opts.style,
        length=opts.length,
        title=title,
        titles_alt=result.get("titles_alt") or [],
        cover_suggestion={"text": title, "photo": "首图建议使用店铺招牌或菜品实拍"},
        pages=pages,
        body=body,
        hashtags=hashtags,
        publish_suggestion={"time": "工作日 18:00-20:00 或周末午间", "tips": "发布后 1 小时内互动最佳"},
    )
