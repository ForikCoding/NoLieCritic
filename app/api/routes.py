"""FastAPI 路由（对应详细设计文档 5.2 节）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_session_factory
from app.core.errors import (
    CODE_MERCHANT_NOT_FOUND,
    CODE_REPORT_NOT_FOUND,
    BusinessError,
)
from app.generator.note import NoteOptions
from app.models.models import AnalysisReport, AuthenticityScore, Merchant, Note, Review, User
from app.schemas.schemas import ApiResponse, MerchantOut, NoteCreate, TaskCreate
from app.services.analyzer import analyze_llm, run_analysis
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
        raise BusinessError(CODE_MERCHANT_NOT_FOUND, "商家不存在")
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
        raise BusinessError(CODE_MERCHANT_NOT_FOUND, "商家不存在")
    # 同步执行规则分析（虚假识别/可信度/评分/报告骨架），直接返回结果
    report = run_analysis(db, body.merchant_id)
    db.commit()
    return ApiResponse(
        data={"report_id": report.id, "status": "done"}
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
        raise BusinessError(CODE_REPORT_NOT_FOUND, "报告不存在")
    # 关联评分
    score = db.get(AuthenticityScore, report.score_id) if report.score_id else None
    return ApiResponse(
        data={
            "report_id": report.id,
            "merchant_id": report.merchant_id,
            "score": {
                "total": float(score.total_score) if score else None,
                "conclusion": score.conclusion if score else None,
                "analyzed": score.analyzed_count if score else None,
                "filtered": score.filtered_count if score else None,
                # 6 维评分拆解（雷达图用）
                "dimensions": [
                    {"key": "behavior", "label": "评论者行为", "score": float(score.dim_behavior or 0)},
                    {"key": "content_quality", "label": "内容质量", "score": float(score.dim_content_quality or 0)},
                    {"key": "time_distribution", "label": "时间分布", "score": float(score.dim_time_distribution or 0)},
                    {"key": "ratio", "label": "好差评比例", "score": float(score.dim_ratio or 0)},
                    {"key": "repurchase", "label": "复购关联", "score": float(score.dim_repurchase or 0)},
                    {"key": "listing_months", "label": "收录时长", "score": float(score.dim_listing_months or 0)},
                ] if score else None,
            } if score else None,
            "dimensions": report.dimensions,
            "positive_consensus": report.positive_consensus,
            "negative_consensus": report.negative_consensus,
            "controversy": report.controversy,
            "keywords": report.keywords,
            "top_dishes": report.top_dishes,
        }
    )


@router.post("/reports/{report_id}/analyze", response_model=ApiResponse)
def analyze_report_llm(report_id: int, db: Session = Depends(get_db)):
    """前端显式触发 LLM 分析（同步执行）：语义分析 + 共识提炼，回填报告。"""
    try:
        report = analyze_llm(db, report_id)
    except ValueError as exc:
        raise BusinessError(CODE_REPORT_NOT_FOUND, str(exc))
    db.commit()
    return ApiResponse(data={"report_id": report.id, "status": "done"})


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
    """生成笔记（同步执行）：LLM 生成文案 + 规则组装分页。"""
    opts = NoteOptions(note_type=body.note_type, style=body.style, length=body.length)
    try:
        note = create_note(db, body.report_id, opts)
    except BusinessError:
        raise  # 业务错误（如需要先 LLM 分析）透传
    except ValueError as exc:
        raise BusinessError(CODE_REPORT_NOT_FOUND, str(exc))
    db.commit()
    return ApiResponse(data={"note_id": note.id, "status": "done"})


@router.get("/reports/{report_id}/notes", response_model=ApiResponse)
def get_report_notes(report_id: int, db: Session = Depends(get_db)):
    """获取报告最新生成的笔记。"""
    note = db.execute(
        select(Note)
        .where(Note.report_id == report_id)
        .order_by(Note.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if note is None:
        raise BusinessError(CODE_REPORT_NOT_FOUND, "笔记不存在")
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


@router.get("/notes/{note_id}", response_model=ApiResponse)
def get_note(note_id: int, db: Session = Depends(get_db)):
    note = db.get(Note, note_id)
    if note is None:
        raise BusinessError(CODE_REPORT_NOT_FOUND, "笔记不存在")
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
