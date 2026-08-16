"""抓包数据的 MySQL 直写器。

对应详细设计文档 3.1 节。抓包插件解析出评论后，直接调用本模块入库，
按 (merchant_id, external_id) 幂等去重。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models.models import Merchant, Review


def _parse_posted_at(time_str: str | None) -> datetime | None:
    """把相对时间文本（「13小时前」「3天前」「8月1日」）近似解析为 datetime。"""
    if not time_str:
        return None
    now = datetime.now()
    m = re.search(r"(\d+)\s*小时前", time_str)
    if m:
        return now - timedelta(hours=int(m.group(1)))
    m = re.search(r"(\d+)\s*天前", time_str)
    if m:
        return now - timedelta(days=int(m.group(1)))
    if "刚刚" in time_str:
        return now
    if "昨天" in time_str:
        return now - timedelta(days=1)
    if "前天" in time_str:
        return now - timedelta(days=2)
    m = re.search(r"(\d+)月(\d+)日", time_str)
    if m:
        return datetime(now.year, int(m.group(1)), int(m.group(2)))
    return None


@dataclass
class ShopContext:
    shop_id: str | None = None
    shop_name: str | None = None
    business_area: str | None = None
    address: str | None = None
    avg_price: float | None = None
    wait_time: str | None = None
    cuisine: str | None = None
    platform_rating: float | None = None


@dataclass
class RawReview:
    external_id: str | None
    username: str | None
    rating: float | None
    content: str | None
    images: list | None
    posted_at: str | None
    source_url: str | None
    raw: dict


class ReviewStore:
    def __init__(self, session_factory: sessionmaker[Session]):
        self._session_factory = session_factory

    def upsert_merchant(self, ctx: ShopContext) -> int:
        """商家信息 upsert，返回 merchant_id。

        - 优先用 shop_id 查重（避免「未知商家」串号）
        - 抓到详情接口后补全 name/address/avg_price/business_area/cuisine
        """
        with self._session_factory() as session:
            merchant = None
            if ctx.shop_id:
                merchant = session.execute(
                    select(Merchant).where(Merchant.shop_id == ctx.shop_id)
                ).scalar_one_or_none()
            if merchant is None and ctx.shop_name:
                merchant = session.execute(
                    select(Merchant).where(Merchant.name == ctx.shop_name)
                ).scalar_one_or_none()

            if merchant is None:
                merchant = Merchant(name=ctx.shop_name or "未知商家")
                session.add(merchant)

            # 补全字段（详情接口数据优先覆盖）
            if ctx.shop_id:
                merchant.shop_id = ctx.shop_id
            if ctx.shop_name:
                merchant.name = ctx.shop_name
            if ctx.business_area is not None:
                merchant.business_area = ctx.business_area
            if ctx.address is not None:
                merchant.address = ctx.address
            if ctx.avg_price is not None:
                merchant.avg_price = ctx.avg_price
            if ctx.cuisine is not None:
                merchant.cuisine = ctx.cuisine
            if ctx.platform_rating is not None:
                merchant.platform_rating = ctx.platform_rating

            session.flush()
            session.commit()
            return merchant.id

    def insert_reviews(self, merchant_id: int, items: list[RawReview]) -> int:
        """批量写入评论，返回新增条数。

        TODO: 用 `INSERT ... ON DUPLICATE KEY UPDATE`（幂等去重），
              当前骨架为直接 add，重复抓取会触发唯一索引冲突。
        """
        count = 0
        with self._session_factory() as session:
            for item in items:
                if not item.external_id:
                    continue
                session.add(
                    Review(
                        merchant_id=merchant_id,
                        external_id=item.external_id,
                        username=item.username,
                        rating=item.rating,
                        content=item.content,
                        images=item.images,
                        posted_at=_parse_posted_at(item.posted_at),
                        source_url=item.source_url,
                        raw=item.raw,
                        capture_time=datetime.now(),
                    )
                )
                count += 1
            session.commit()
        return count
