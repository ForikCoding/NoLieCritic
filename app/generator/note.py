"""笔记生成：调用 LLM 生成小红书笔记（标题/正文/分页/标签）。

对应详细设计文档 3.7 节。硬约束：所有数字直接引用报告，禁止编造。
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from app.core.llm import call_llm
from app.models.models import AnalysisReport, Note


@dataclass
class NoteOptions:
    note_type: str = "种草"   # 种草/避雷/中立/对比
    style: str = "口语化"      # 口语化/文艺/简短直接
    length: str = "长篇"       # 短篇/长篇


_SYSTEM_PROMPT = """你是一名小红书爆款笔记写手。根据下面的真食评分析报告，生成一篇{note_type}笔记。

【数据引用硬约束（必须遵守）】
1. 所有数字（真实性评分、样本量、剔除疑似评论数、各维度提及率、共识提及率）
   必须与分析报告完全一致，禁止改写、夸大或编造。
2. 禁止编造报告中不存在的评论原文、菜品、价格、地址。
3. 每个数据点附带统计口径（如「847 条评论中提及率 78%」）。

【风格】{style}　【篇幅】{length}

输出 JSON：
{{
  "title": "",
  "titles_alt": [],
  "cover_suggestion": {{}},
  "pages": [{{"page":1,"type":"cover","content":{{}}}}, ...],
  "body": "",
  "hashtags": [],
  "publish_suggestion": {{}}
}}"""


def _report_to_dict(report: AnalysisReport) -> dict:
    """将报告组装为传给 LLM 的 JSON。

    TODO: 关联 authenticity_scores，拼接评分/共识/关键词/菜品完整结构。
    """
    return {
        "report_id": report.id,
        "dimensions": report.dimensions,
        "positive_consensus": report.positive_consensus,
        "negative_consensus": report.negative_consensus,
        "controversy": report.controversy,
        "keywords": report.keywords,
        "top_dishes": report.top_dishes,
        # TODO: score（真实性评分/样本量/剔除数/评分拆解）
    }


def generate_note(report: AnalysisReport, opts: NoteOptions | None = None) -> Note:
    """生成笔记（未提交）。"""
    opts = opts or NoteOptions()
    system = _SYSTEM_PROMPT.format(
        note_type=opts.note_type, style=opts.style, length=opts.length
    )
    report_json = json.dumps(_report_to_dict(report), ensure_ascii=False)
    result = call_llm(system, f"【分析报告】\n{report_json}", json_mode=True)
    assert isinstance(result, dict)

    return Note(
        report_id=report.id,
        note_type=opts.note_type,
        style=opts.style,
        length=opts.length,
        title=result.get("title"),
        titles_alt=result.get("titles_alt"),
        cover_suggestion=result.get("cover_suggestion"),
        pages=result.get("pages"),
        body=result.get("body"),
        hashtags=result.get("hashtags"),
        publish_suggestion=result.get("publish_suggestion"),
    )
