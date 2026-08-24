"""验证 LLM 生成的共识/菜品是否真实出现在评论中。

逐条检查 positive_consensus / negative_consensus / controversy / top_dishes，
按 keywords 字段在真实评论中做子串匹配，输出命中率 + 证据评论。

用法：.venv/Scripts/python.exe scripts/verify_consensus.py [report_id]
"""
from __future__ import annotations

import sys

from app.core.db import get_session_factory
from app.models.models import AnalysisReport, Review


def _find_supporting_reviews(reviews: list[Review], keywords: list[str]) -> list[Review]:
    """找到至少命中一个 keyword 的评论（子串匹配）。"""
    kws = [k for k in (keywords or []) if k]
    if not kws:
        return []
    hits: list[Review] = []
    for r in reviews:
        content = r.content or ""
        if any(kw in content for kw in kws):
            hits.append(r)
    return hits


def _print_item(label: str, verified: bool, rate: float, hits: list[Review],
                text_or_name: str, extra: str = "") -> None:
    flag = "✓" if verified else "✗"
    print(f"  {flag} [{label}] rate={rate * 100:5.1f}% verified_by={len(hits)} 评论")
    print(f"      text: {text_or_name}")
    if extra:
        print(f"      {extra}")
    if hits:
        for r in hits[:2]:
            snippet = (r.content or "")[:120].replace("\n", " ")
            print(f"      → #{r.id} (⭐{r.rating}): {snippet}...")
    elif verified is False:
        print(f"      ⚠️  该条在真实评论中找不到任何 keyword 命中——疑似 LLM 编造")


def _verify_consensus(reviews: list[Review], items: list[dict] | None, header: str) -> None:
    items = items or []
    print(f"\n=== {header} ({len(items)} 条) ===")
    if not items:
        print("  (无数据)")
        return
    verified_count = 0
    for i, it in enumerate(items, 1):
        text = it.get("text") or ""
        kws = it.get("keywords") or []
        hits = _find_supporting_reviews(reviews, kws)
        rate = it.get("mention_rate") or 0.0
        if hits:
            verified_count += 1
        _print_item(str(i), bool(hits), rate, hits, text, f"keywords: {kws}")
    print(f"\n  📊 验证通过率: {verified_count}/{len(items)} = {verified_count / len(items) * 100:.0f}%")


def _verify_dishes(reviews: list[Review], items: list[dict] | None, header: str) -> None:
    items = items or []
    print(f"\n=== {header} ({len(items)} 道) ===")
    if not items:
        print("  (无数据)")
        return
    verified_count = 0
    for i, it in enumerate(items, 1):
        name = it.get("name") or ""
        hits = _find_supporting_reviews(reviews, [name])
        rate = it.get("mention_rate") or 0.0
        if hits:
            verified_count += 1
        _print_item(
            str(i), bool(hits), rate, hits,
            text_or_name=name,
            extra=f"praise: {it.get('praise')}",
        )
    print(f"\n  📊 菜品验证通过率: {verified_count}/{len(items)} = {verified_count / len(items) * 100:.0f}%")


def main() -> int:
    report_id = int(sys.argv[1]) if len(sys.argv) > 1 else 2

    factory = get_session_factory()
    s = factory()
    r = s.get(AnalysisReport, report_id)
    if r is None:
        print(f"❌ 报告 #{report_id} 不存在")
        return 1

    real = (
        s.query(Review)
        .filter(Review.merchant_id == r.merchant_id, Review.is_suspected == False)
        .all()
    )

    print(f"📋 Report #{report_id}  merchant_id={r.merchant_id}")
    print(f"📦 真实评论（剔除疑似刷评后）: {len(real)} 条")

    _verify_consensus(real, r.positive_consensus, "👍 positive_consensus（好评共识）")
    _verify_consensus(real, r.negative_consensus, "👎 negative_consensus（差评共识）")
    _verify_consensus(real, r.controversy, "⚠️ controversy（争议点）")
    _verify_dishes(real, r.top_dishes, "🥇 top_dishes（高分菜品）")

    print("\n=== 总结 ===")
    total_consensus = (
        len(r.positive_consensus or []) +
        len(r.negative_consensus or []) +
        len(r.controversy or [])
    )
    print(f"  共识条数合计: {total_consensus}")
    print(f"  菜品条数合计: {len(r.top_dishes or [])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
