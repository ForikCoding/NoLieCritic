"""API 请求/响应 Pydantic 契约。

对应详细设计文档第 5 章「接口详细设计」。
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ApiResponse(BaseModel):
    """统一响应结构：{ code, message, data }。"""

    code: int = 0
    message: str = "ok"
    data: dict | list | None = None


class MerchantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shop_id: str | None = None
    name: str
    business_area: str | None = None
    address: str | None = None
    avg_price: float | None = None
    wait_time: str | None = None
    cuisine: str | None = None
    platform_rating: float | None = None
    listing_months: int | None = None


class TaskCreate(BaseModel):
    merchant_id: int


class TaskOut(BaseModel):
    task_id: int


class TaskStatusOut(BaseModel):
    status: str
    progress: int
    report_id: int | None = None
    error: str | None = None
    heartbeat: str | None = None


class NoteCreate(BaseModel):
    report_id: int
    note_type: str = "种草"     # 种草/避雷/中立/对比
    style: str = "口语化"        # 口语化/文艺/简短直接
    length: str = "长篇"         # 短篇/长篇


class NoteOut(BaseModel):
    note_id: int
