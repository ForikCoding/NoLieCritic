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

from app.core.logging import get_logger
from app.models.models import Merchant, Review, User

logger = get_logger("ingestion")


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
    user_id: str | None          # 平台用户 ID（feedUser.userId）
    avatar: str | None           # 头像 URL
    user_level: int | None       # 用户等级（Lv）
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

    def _upsert_user(self, session: Session, item: RawReview, merchant_id: int) -> int | None:
        """用户信息 upsert + 画像增量更新，返回 user.id（无 user_id 时返回 None）。

        匿名用户（userId = -1 或 0）不入库，避免多条匿名评论错误聚合成一个用户。
        """
        if not item.user_id or item.user_id in ("-1", "0"):
            return None
        user = session.execute(
            select(User).where(User.external_id == item.user_id)
        ).scalar_one_or_none()
        if user is None:
            user = User(external_id=item.user_id, nickname=item.username)
            session.add(user)
            session.flush()

        # 基础信息补全（有值才覆盖）
        if item.username and not user.nickname:
            user.nickname = item.username
        if item.avatar and not user.avatar:
            user.avatar = item.avatar
        if item.user_level and not user.user_level:
            user.user_level = item.user_level

        # 增量更新用户画像（profile）
        profile = dict(user.profile or {})
        prev_count = profile.get("review_count", 0)
        new_count = prev_count + 1
        rating = float(item.rating) if item.rating is not None else 0.0
        is_pos = 1.0 if rating >= 4 else 0.0
        has_img = 1.0 if item.images else 0.0
        content_len = len(item.content or "")
        profile["review_count"] = new_count
        profile["avg_rating"] = (float(profile.get("avg_rating", 0.0)) * prev_count + rating) / new_count
        profile["positive_ratio"] = (float(profile.get("positive_ratio", 0.0)) * prev_count + is_pos) / new_count
        profile["avg_content_length"] = (float(profile.get("avg_content_length", 0.0)) * prev_count + content_len) / new_count
        profile["image_ratio"] = (float(profile.get("image_ratio", 0.0)) * prev_count + has_img) / new_count
        # 商家去重计数
        merchant_ids = set(profile.get("merchant_ids", []))
        merchant_ids.add(merchant_id)
        profile["merchant_ids"] = list(merchant_ids)
        profile["merchant_count"] = len(merchant_ids)
        user.profile = profile

        return user.id

    def insert_reviews(self, merchant_id: int, items: list[RawReview]) -> int:
        """批量写入评论，返回新增条数。

        用 `INSERT ... ON DUPLICATE KEY UPDATE` 幂等去重（唯一索引
        uk_reviews_merchant_external）：重复抓取的评论覆盖更新而非报错。
        """
        from sqlalchemy.dialects.mysql import insert as mysql_insert

        count = 0
        with self._session_factory() as session:
            for item in items:
                if not item.external_id:
                    continue
                user_id = self._upsert_user(session, item, merchant_id)
                now = datetime.now()
                stmt = mysql_insert(Review).values(
                    merchant_id=merchant_id,
                    user_id=user_id,
                    external_id=item.external_id,
                    username=item.username,
                    rating=item.rating,
                    content=item.content,
                    images=item.images,
                    posted_at=_parse_posted_at(item.posted_at),
                    source_url=item.source_url,
                    raw=item.raw,
                    capture_time=now,
                )
                # 唯一键冲突时覆盖更新（幂等去重）
                stmt = stmt.on_duplicate_key_update(
                    username=stmt.inserted.username,
                    rating=stmt.inserted.rating,
                    content=stmt.inserted.content,
                    images=stmt.inserted.images,
                    posted_at=stmt.inserted.posted_at,
                    source_url=stmt.inserted.source_url,
                    raw=stmt.inserted.raw,
                    user_id=stmt.inserted.user_id,
                    capture_time=now,
                )
                session.execute(stmt)
                count += 1
            session.commit()
        logger.info(f"评论入库 merchant_id={merchant_id} 新增/更新={count} 条")
        return count
