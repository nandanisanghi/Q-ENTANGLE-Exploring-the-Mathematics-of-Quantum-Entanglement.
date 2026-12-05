"""FastAPI application entry point."""

from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.routes import router
from app.core.config import BACKEND_ROOT, get_settings
from app.core.errors import QEError
from app.core.logging import configure_logging

log = logging.getLogger("qentangle.api")


def run_migrations() -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
    command.upgrade(cfg, "head")


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging(os.environ.get("QE_LOG_LEVEL", "INFO"))
    if get_settings().run_migrations_on_startup:
        run_migrations()
    from app.services.discovery_service import mark_interrupted_jobs
    from app.services.settings_service import load_from_db

    load_from_db()
    mark_interrupted_jobs()
    log.info("Q-ENTANGLE backend started", extra={"path": "startup"})
    yield


app = FastAPI(
    title="Q-ENTANGLE API",
    version=__version__,
    description="Computational discovery, classification, verification and evaluation of multipartite entanglement "
                "(classical simulation only).",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def access_log(request: Request, call_next):
    t = time.perf_counter()
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        log.info("request", extra={"path": request.url.path, "method": request.method, "status": response.status_code,
                                   "duration_ms": round((time.perf_counter() - t) * 1000, 2)})
    return response


@app.exception_handler(QEError)
async def qe_error(_: Request, exc: QEError) -> JSONResponse:
    from app.core.serialize import to_jsonable

    log.warning(exc.message, extra={"error_code": exc.code})
    return JSONResponse(status_code=exc.status_code,
                        content={"error": exc.code, "message": exc.message, "details": to_jsonable(exc.details)})


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    from app.core.serialize import to_jsonable

    return JSONResponse(status_code=422, content={"error": "invalid_request", "message": "request validation failed",
                                                  "details": to_jsonable(exc.errors())})


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception) -> JSONResponse:  # pragma: no cover
    log.exception("unhandled error")
    return JSONResponse(status_code=500, content={"error": "internal_error", "message": f"{type(exc).__name__}: {exc}"})


app.include_router(router)

# Optional: serve a built frontend from the same process (single-container / local mode).
_dist = Path(os.environ.get("QE_FRONTEND_DIST", BACKEND_ROOT.parent / "frontend" / "dist"))
if _dist.is_dir() and (_dist / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        candidate = _dist / path
        if path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_dist / "index.html")
