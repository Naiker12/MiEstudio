from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from api.assets import router as assets_router
from api.brand_kits import router as brand_kits_router
from api.collections import router as collections_router
from api.duplicates import router as duplicates_router
from api.extras import router as extras_router
from api.health import router as health_router
from api.imports import router as imports_router
from api.integrations import router as integrations_router
from api.media_files import router as media_router
from api.search import router as search_router
from api.settings import router as settings_router
from api.sources import router as sources_router
from api.sse import router as sse_router
from api.studio import router as studio_router
from api.system import router as system_router
from api.templates import router as templates_router
from api.trash import router as trash_router
from db import init_database
from api.collections import seed_default_collections
from pipelines.carousel import seed_default_brand_kits
from pipelines.search_index import sync_all_fts_index
from services.studio.templates_seed import seed_default_templates
from workers.recovery import requeue_pending
from workers.watcher import start_watcher, stop_watcher


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_database()
    seed_default_brand_kits()
    seed_default_templates()
    seed_default_collections()
    sync_all_fts_index()
    requeue_pending()
    start_watcher()
    try:
        yield
    finally:
        stop_watcher()


app = FastAPI(
    title="MiEstudio API",
    version="1.0.0",
    description="API local-first de MiEstudio (Etapas 0–5 completas)",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Last-Event-ID"],
)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "testserver"],
)

app.include_router(health_router)
app.include_router(imports_router)
app.include_router(assets_router)
app.include_router(brand_kits_router)
app.include_router(media_router)
app.include_router(search_router)
app.include_router(studio_router)
app.include_router(templates_router)
app.include_router(extras_router)
app.include_router(integrations_router)
app.include_router(collections_router)
app.include_router(duplicates_router)
app.include_router(settings_router)
app.include_router(sources_router)
app.include_router(system_router)
app.include_router(trash_router)
app.include_router(sse_router)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else {}
    field = ".".join(str(p) for p in first.get("loc", []) if p != "body")
    msg = first.get("msg", "Revisa los datos enviados.")
    detail = f"Dato inválido en {field}: {msg}" if field else f"Dato inválido: {msg}"
    return JSONResponse(status_code=422, content={"detail": detail, "message": detail})


@app.exception_handler(Exception)
async def unhandled_error_handler(_request: Request, _exc: Exception) -> JSONResponse:
    detail = "Ocurrió un error interno al procesar tu solicitud. Inténtalo de nuevo."
    return JSONResponse(status_code=500, content={"detail": detail, "message": detail})


@app.get("/")
def root() -> dict[str, str]:
    return {"app": "MiEstudio", "stage": "5", "health": "/health"}
