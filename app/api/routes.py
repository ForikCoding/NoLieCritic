"""FastAPI 路由（对应详细设计文档 5.2 节）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_session_factory
from app.generator.note import NoteOptions
from app.models.models import AnalysisReport, AnalysisTask, Merchant, Note, Review, TaskStatus, User
from app.schemas.schemas import (
    ApiResponse,
    MerchantOut,
    NoteCreate,
    NoteOut,
    TaskCreate,
    TaskOut,
    TaskStatusOut,
)
from app.services.note_service import create_note

router = APIRouter()


def get_db():
    factory = get_session_factory()
    with factory() as session:
        yield session


@router.get("/merchants", response_model=ApiResponse)
def list_merchants(db: Session = Depends(get_db)):
    merchants = db.execute(select(Merchant).order_by(Merchant.id.desc())).scalars().all()
    return ApiResponse(
        data={"items": [MerchantOut.model_validate(m).model_dump() for m in merchants]}
    )


@router.get("/merchants/{merchant_id}", response_model=ApiResponse)
def get_merchant(merchant_id: int, db: Session = Depends(get_db)):
    merchant = db.get(Merchant, merchant_id)
    if merchant is None:
        raise HTTPException(status_code=404, detail="商家不存在")
    return ApiResponse(data=MerchantOut.model_validate(merchant).model_dump())


@router.get("/users", response_model=ApiResponse)
def list_users(page: int = 1, page_size: int = 20, db: Session = Depends(get_db)):
    total = db.execute(select(func.count()).select_from(User)).scalar() or 0
    users = db.execute(
        select(User).order_by(User.id).offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    return ApiResponse(
        data={
            "items": [
                {
                    "id": u.id,
                    "external_id": u.external_id,
                    "nickname": u.nickname,
                    "avatar": u.avatar,
                    "user_level": u.user_level,
                    "is_fake_account": u.is_fake_account,
                    "review_count": (u.profile or {}).get("review_count"),
                    "positive_ratio": (u.profile or {}).get("positive_ratio"),
                    "merchant_count": (u.profile or {}).get("merchant_count"),
                    "abnormal_flags": u.abnormal_flags,
                }
                for u in users
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.post("/tasks", response_model=ApiResponse)
def create_task(body: TaskCreate, db: Session = Depends(get_db)):
    if db.get(Merchant, body.merchant_id) is None:
        raise HTTPException(status_code=404, detail="商家不存在")
    task = AnalysisTask(merchant_id=body.merchant_id, status=TaskStatus.PENDING)
    db.add(task)
    db.commit()
    db.refresh(task)
    return ApiResponse(data=TaskOut(task_id=task.id).model_dump())


@router.get("/tasks/{task_id}", response_model=ApiResponse)
def get_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(AnalysisTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    # TODO: 任务成功后回填 report_id（查该商家最新报告）
    return ApiResponse(
        data=TaskStatusOut(
            status=task.status.value, progress=task.progress, error=task.error
        ).model_dump()
    )


@router.get("/merchants/{merchant_id}/report", response_model=ApiResponse)
def get_report(merchant_id: int, db: Session = Depends(get_db)):
    report = db.execute(
        select(AnalysisReport)
        .where(AnalysisReport.merchant_id == merchant_id)
        .order_by(AnalysisReport.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=404, detail="报告不存在")
    # TODO: 关联 authenticity_scores，返回完整报告 JSON（含评分）
    return ApiResponse(
        data={
            "report_id": report.id,
            "merchant_id": report.merchant_id,
            "dimensions": report.dimensions,
            "positive_consensus": report.positive_consensus,
            "negative_consensus": report.negative_consensus,
            "controversy": report.controversy,
            "keywords": report.keywords,
            "top_dishes": report.top_dishes,
        }
    )


@router.get("/merchants/{merchant_id}/reviews", response_model=ApiResponse)
def list_reviews(merchant_id: int, page: int = 1, page_size: int = 20, db: Session = Depends(get_db)):
    total = db.execute(
        select(func.count()).select_from(Review).where(Review.merchant_id == merchant_id)
    ).scalar() or 0
    rows = db.execute(
        select(Review, User)
        .outerjoin(User, Review.user_id == User.id)
        .where(Review.merchant_id == merchant_id)
        .order_by(Review.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ApiResponse(
        data={
            "items": [
                {
                    "id": r.id,
                    "external_id": r.external_id,
                    "username": r.username,
                    "user": {
                        "avatar": u.avatar,
                        "user_level": u.user_level,
                        "is_fake_account": u.is_fake_account,
                        "review_count": (u.profile or {}).get("review_count"),
                        "positive_ratio": (u.profile or {}).get("positive_ratio"),
                        "merchant_count": (u.profile or {}).get("merchant_count"),
                        "abnormal_flags": u.abnormal_flags,
                    } if u else None,
                    "rating": float(r.rating) if r.rating is not None else None,
                    "content": r.content,
                    "images": r.images,
                    "posted_at": r.posted_at.isoformat() if r.posted_at else None,
                    "is_suspected": r.is_suspected,
                    "credibility_level": r.credibility_level.value if r.credibility_level else None,
                }
                for r, u in rows
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.post("/notes", response_model=ApiResponse)
def create_note_api(body: NoteCreate, db: Session = Depends(get_db)):
    opts = NoteOptions(note_type=body.note_type, style=body.style, length=body.length)
    try:
        note = create_note(db, body.report_id, opts)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    db.commit()
    return ApiResponse(data=NoteOut(note_id=note.id).model_dump())


@router.get("/notes/{note_id}", response_model=ApiResponse)
def get_note(note_id: int, db: Session = Depends(get_db)):
    note = db.get(Note, note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="笔记不存在")
    return ApiResponse(
        data={
            "note_id": note.id,
            "note_type": note.note_type,
            "style": note.style,
            "length": note.length,
            "title": note.title,
            "titles_alt": note.titles_alt,
            "cover_suggestion": note.cover_suggestion,
            "pages": note.pages,
            "body": note.body,
            "hashtags": note.hashtags,
            "publish_suggestion": note.publish_suggestion,
        }
    )
