import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout

from app.config import get_settings
from app.routers import chat, orders, products
from app.services import data_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("shopai")

__version__ = "1.0.0"


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    logger.info(
        "Starting ShopAI API: data=%s, ai=%s",
        "postgres" if settings.postgres_enabled else "mock",
        settings.openai_model if settings.openai_enabled else "fallback",
    )
    yield
    data_service.close_pool()


app = FastAPI(
    title="ShopAI Assistant API",
    description="Backend FastAPI cho demo sàn thương mại điện tử có bot chăm sóc khách hàng dùng AI.",
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().frontend_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

app.include_router(products.router)
app.include_router(orders.router)
app.include_router(chat.router)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    errors = []
    for error in exc.errors():
        field = ".".join(str(part) for part in error["loc"] if part not in ("body", "query", "path"))
        message = error["msg"].removeprefix("Value error, ")
        errors.append({"field": field, "message": message})
    detail = "; ".join(f"{e['field']}: {e['message']}" if e["field"] else e["message"] for e in errors)
    return JSONResponse(status_code=422, content={"detail": detail or "Dữ liệu không hợp lệ", "errors": errors})


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(PoolTimeout)
async def database_unavailable_handler(_: Request, exc: Exception):
    logger.error("Database unavailable: %s", exc)
    return JSONResponse(status_code=503, content={"detail": "Cơ sở dữ liệu tạm thời không phản hồi, thử lại sau nhé."})


@app.get("/api/health", tags=["health"])
def health_check():
    settings = get_settings()
    database_ok = data_service.check_database()
    body = {
        "status": "ok" if database_ok else "degraded",
        "version": __version__,
        "data_source": "postgres" if settings.postgres_enabled else "mock",
        "database": "ok" if database_ok else "unavailable",
        "ai": "openai" if settings.openai_enabled else "fallback",
    }
    return JSONResponse(status_code=200 if database_ok else 503, content=body)
