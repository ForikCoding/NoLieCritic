"""FastAPI 应用入口。"""
from __future__ import annotations

import time

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import router
from app.core.errors import CODE_PARAM_ERROR, CODE_SUCCESS, BusinessError
from app.core.logging import get_logger, setup_logging

# 初始化日志（控制台 + 文件 output/logs/app.log）
setup_logging()
logger = get_logger("api")

app = FastAPI(title="真探 NoLieCritic", version="0.1.0")

# 允许前端开发服务器跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def access_log_middleware(request: Request, call_next):
    """请求访问日志：方法 / 路径 / 耗时 / 状态码。"""
    start = time.time()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception(f"请求异常 {request.method} {request.url.path}")
        raise
    elapsed_ms = (time.time() - start) * 1000
    logger.info(
        f"{request.method} {request.url.path} → {response.status_code} "
        f"({elapsed_ms:.0f}ms)"
    )
    return response


@app.exception_handler(BusinessError)
async def business_error_handler(request: Request, exc: BusinessError) -> JSONResponse:
    """业务异常 → { code, message, data }，HTTP 状态码映射见 errors.py。"""
    return JSONResponse(
        status_code=exc.http_status,
        content={"code": exc.code, "message": exc.message, "data": None},
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """HTTPException → 统一响应结构（保留原有状态码，code 用状态码）。"""
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.status_code, "message": str(exc.detail), "data": None},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """参数校验错误 → 40001 参数错误。"""
    return JSONResponse(
        status_code=400,
        content={
            "code": CODE_PARAM_ERROR,
            "message": f"参数错误: {exc.errors()}",
            "data": None,
        },
    )


app.include_router(router, prefix="/api/v1")
