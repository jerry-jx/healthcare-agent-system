"""FastAPI 主入口。"""
from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import auth, business, chat, documents, misc
from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.logging import setup_logging, get_logger
from app.core.metrics import HTTP_LATENCY, HTTP_REQUESTS
from app.models import *  # noqa: F401,F403 确保全部模型注册到 Base.metadata
from app.schemas.common import error_body

log = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    setup_logging()
    from app.db.base import Base
    from app.db.session import get_engine

    engine = get_engine()
    # 开发模式（SQLite）自动建表；生产使用 Alembic 迁移
    if settings.is_sqlite:
        Base.metadata.create_all(engine)

    # 启动图运行时（含 checkpointer）
    from app.agents.graph import graph_runtime

    await graph_runtime().start()

    # 启动 outbox worker（task_broker=outbox 时）
    worker = None
    if settings.task_broker == "outbox":
        from app.workers.outbox import OutboxWorker

        worker = OutboxWorker()
        worker.start()

    log.info("app started", extra={"ctx": {"environment": settings.environment}})
    app.state.outbox_worker = worker
    try:
        yield
    finally:
        if worker is not None:
            await worker.stop()
        await graph_runtime().stop()
        from app.services.llm_client import llm_client
        from app.services.embedding_client import embedding_client

        await llm_client().close()
        await embedding_client().close()
        log.info("app stopped")


app = FastAPI(
    title=get_settings().app_name,
    version="1.0.0",
    description="非诊断型康养服务工作辅助系统。医疗安全红线：本系统不用于疾病诊断或替代医生。",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    request.state.request_id = request_id
    start = time.monotonic()
    try:
        response = await call_next(request)
    except ApiError as exc:
        response = JSONResponse(
            status_code=exc.status_code,
            content=error_body(exc.code, exc.message, exc.details, request_id),
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("unhandled error", extra={"ctx": {"path": request.url.path}})
        response = JSONResponse(
            status_code=500,
            content=error_body("INTERNAL_ERROR", "服务内部错误", None, request_id),
        )
    duration = time.monotonic() - start
    response.headers["X-Request-ID"] = request_id
    path_template = request.url.path
    HTTP_REQUESTS.labels(method=request.method, path=path_template, status=response.status_code).inc()
    HTTP_LATENCY.labels(method=request.method, path=path_template).observe(duration)
    return response


# 请求体大小限制由 ASGI 层处理；此处注册错误处理器
@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(exc.code, exc.message, exc.details, getattr(request.state, "request_id", None)),
    )


api_prefix = get_settings().api_prefix
app.include_router(auth.router, prefix=api_prefix)
app.include_router(business.router, prefix=api_prefix)
app.include_router(chat.router, prefix=api_prefix)
app.include_router(documents.router, prefix=api_prefix)
app.include_router(misc.router, prefix=api_prefix)
