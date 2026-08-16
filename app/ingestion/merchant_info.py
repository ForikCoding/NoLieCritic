"""商家基础信息提取（对应抓包插件的 extract_shop_context）。"""
from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from app.ingestion.store import ShopContext

# 商家 ID / 名称候选字段（启发式，大小写不敏感）
_SHOP_ID_FIELDS = {"shopid", "poiid", "businessid", "merchantid"}
_SHOP_NAME_FIELDS = {"shopname", "poiname", "merchantname", "name", "title"}


def extract_shop_context(url: str, data: dict) -> ShopContext:
    """从请求 URL 查询串和响应 JSON 提取商家上下文。

    TODO: 补充从响应体提取 address/avg_price/wait_time/cuisine 等字段。
    """
    ctx = ShopContext()
    query = parse_qs(urlparse(url).query)
    for key, values in query.items():
        low = key.lower()
        if low in _SHOP_ID_FIELDS and values:
            ctx.shop_id = values[0]
        if low in _SHOP_NAME_FIELDS and values:
            ctx.shop_name = values[0]

    if isinstance(data, dict):
        # TODO: 递归扫描响应体，提取 shop_id/shop_name/address/avg_price 等
        pass
    return ctx
