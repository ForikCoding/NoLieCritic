"""SQLAlchemy 数据模型（对应 scripts/schema.sql 的 6 张表）。

详细设计文档：NoLieCritic-LDD.md 第 4 章。
"""
from __future__ import annotations

import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """ORM 基类。"""


class CredibilityLevel(str, enum.Enum):
    """评论可信度三档（🟢高 / 🟡中 / 🔴低）。"""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class TaskStatus(str, enum.Enum):
    """分析任务状态机。"""

    PENDING = "PENDING"
    ANALYZING = "ANALYZING"
    GENERATING = "GENERATING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class Merchant(Base):
    __tablename__ = "merchants"
    __table_args__ = (
        Index("uk_merchants_shop_id", "shop_id", unique=True),
        Index("idx_merchants_name", "name"),
        Index("idx_merchants_platform", "source_platform"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    shop_id: Mapped[str | None] = mapped_column(String(64))  # 平台商家唯一 ID
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    business_area: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(String(512))
    avg_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    wait_time: Mapped[str | None] = mapped_column(String(64))
    cuisine: Mapped[str | None] = mapped_column(String(64))
    platform_rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 1))
    source_url: Mapped[str | None] = mapped_column(String(512))
    source_platform: Mapped[str | None] = mapped_column(String(32))
    listing_months: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("uk_users_external_id", "external_id", unique=True),
        Index("idx_users_fake", "is_fake_account"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    external_id: Mapped[str | None] = mapped_column(String(64))  # 平台用户 ID
    nickname: Mapped[str | None] = mapped_column(String(128))
    avatar: Mapped[str | None] = mapped_column(String(512))
    user_level: Mapped[int | None] = mapped_column(Integer)
    profile: Mapped[dict | None] = mapped_column(JSON)
    abnormal_flags: Mapped[dict | None] = mapped_column(JSON)
    is_fake_account: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        Index("uk_reviews_merchant_external", "merchant_id", "external_id", unique=True),
        Index("idx_reviews_merchant", "merchant_id"),
        Index("idx_reviews_user", "user_id"),
        Index("idx_reviews_credibility", "credibility_level"),
        Index("idx_reviews_suspected", "is_suspected"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    merchant_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    external_id: Mapped[str | None] = mapped_column(String(64))
    username: Mapped[str | None] = mapped_column(String(128))
    rating: Mapped[Decimal | None] = mapped_column(Numeric(2, 1))
    content: Mapped[str | None] = mapped_column(Text)
    images: Mapped[dict | list | None] = mapped_column(JSON)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime)
    raw: Mapped[dict | None] = mapped_column(JSON)
    capture_time: Mapped[datetime | None] = mapped_column(DateTime)
    source_url: Mapped[str | None] = mapped_column(String(512))
    is_suspected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    credibility_level: Mapped[CredibilityLevel | None] = mapped_column(Enum(CredibilityLevel))
    features: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class AuthenticityScore(Base):
    __tablename__ = "authenticity_scores"
    __table_args__ = (Index("idx_scores_merchant", "merchant_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    merchant_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    total_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    dim_behavior: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    dim_content_quality: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    dim_time_distribution: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    dim_ratio: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    dim_repurchase: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    dim_listing_months: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    weights: Mapped[dict | None] = mapped_column(JSON)
    analyzed_count: Mapped[int | None] = mapped_column(Integer)
    filtered_count: Mapped[int | None] = mapped_column(Integer)
    conclusion: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class AnalysisReport(Base):
    __tablename__ = "analysis_reports"
    __table_args__ = (
        Index("idx_reports_merchant", "merchant_id"),
        Index("idx_reports_score", "score_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    merchant_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    score_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("authenticity_scores.id", ondelete="SET NULL")
    )
    dimensions: Mapped[dict | None] = mapped_column(JSON)
    positive_consensus: Mapped[list | None] = mapped_column(JSON)
    negative_consensus: Mapped[list | None] = mapped_column(JSON)
    controversy: Mapped[list | None] = mapped_column(JSON)
    keywords: Mapped[dict | None] = mapped_column(JSON)
    top_dishes: Mapped[list | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class Note(Base):
    __tablename__ = "notes"
    __table_args__ = (Index("idx_notes_report", "report_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    report_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("analysis_reports.id", ondelete="CASCADE"), nullable=False
    )
    note_type: Mapped[str | None] = mapped_column(String(32))  # 种草/避雷/中立/对比
    style: Mapped[str | None] = mapped_column(String(32))      # 口语化/文艺/简短直接
    length: Mapped[str | None] = mapped_column(String(32))     # 短篇/长篇
    title: Mapped[str | None] = mapped_column(String(512))
    titles_alt: Mapped[list | None] = mapped_column(JSON)
    cover_suggestion: Mapped[dict | None] = mapped_column(JSON)
    pages: Mapped[list | None] = mapped_column(JSON)
    body: Mapped[str | None] = mapped_column(Text)
    hashtags: Mapped[list | None] = mapped_column(JSON)
    publish_suggestion: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class AnalysisTask(Base):
    __tablename__ = "analysis_tasks"
    __table_args__ = (
        Index("idx_tasks_merchant", "merchant_id"),
        Index("idx_tasks_status", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    merchant_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False
    )
    report_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("analysis_reports.id", ondelete="SET NULL")
    )  # LLM 分析任务的目标报告；空 = 规则分析任务
    note_type: Mapped[str | None] = mapped_column(String(32))  # 非空 = 笔记生成任务（种草/避雷/中立/对比）
    status: Mapped[TaskStatus] = mapped_column(
        Enum(TaskStatus), default=TaskStatus.PENDING, nullable=False
    )
    progress: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    heartbeat: Mapped[datetime | None] = mapped_column(DateTime)  # 心跳：worker 处理时定期更新，前端据此判断任务是否活跃
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
