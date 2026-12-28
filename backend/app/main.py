"""FastAPI application entrypoint for Playlist Gen's."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.effects import router as effects_router, seed_builtin_presets
from app.api.playlists import router as playlists_router
from app.api.preview import router as preview_router
from app.api.projects import router as projects_router
from app.api.render import router as render_router
from app.api.system import router as system_router
from app.config import settings
from app.core.cleanup import cleanup_temp_files
from app.core.render_manager import render_manager
from app.db.session import AsyncSessionLocal, dispose_db, init_db
from app.effects.plugin_loader import reload_plugins
from app.schemas.common import ApiErrorResponse


class AppError(Exception):
    """Structured domain exception converted to deterministic HTTP JSON payloads."""

    def __init__(
        self,
        error_code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.status_code = status_code
        self.details = details if details is not None else {}


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Ensure local runtime directories and SQLite WAL schema exist before handling requests."""
    settings.ensure_workspace_dirs()
    await init_db()
    reload_plugins()
    async with AsyncSessionLocal() as session:
        await seed_builtin_presets(session)
    await render_manager.recover_interrupted_jobs()
    cleanup_temp_files(max_age_seconds=3600.0, include_previews=True)
    try:
        yield
    finally:
        await dispose_db()


def create_app() -> FastAPI:
    """Instantiate and configure the FastAPI application."""
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    @application.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        payload = ApiErrorResponse(
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @application.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse | FileResponse:
        if (
            exc.status_code == 404
            and request.method == "GET"
            and not request.url.path.startswith("/api/")
        ):
            dist_dir = settings.frontend_dist_dir.resolve()
            index_file = dist_dir / "index.html"
            if index_file.is_file():
                rel = request.url.path.lstrip("/")
                if rel:
                    candidate = (dist_dir / rel).resolve()
                    try:
                        candidate.relative_to(dist_dir)
                        if candidate.is_file():
                            return FileResponse(path=str(candidate))
                    except ValueError:
                        pass
                return FileResponse(path=str(index_file), media_type="text/html")

        if isinstance(exc.detail, dict) and "error_code" in exc.detail and "message" in exc.detail:
            payload = ApiErrorResponse(
                error_code=str(exc.detail["error_code"]),
                message=str(exc.detail["message"]),
                details=dict(exc.detail.get("details", {})),
            )
        else:
            payload = ApiErrorResponse(
                error_code=f"HTTP_{exc.status_code}",
                message=str(exc.detail),
                details={},
            )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        payload = ApiErrorResponse(
            error_code="VALIDATION_ERROR",
            message="Request payload validation failed.",
            details={"errors": jsonable_encoder(exc.errors())},
        )
        return JSONResponse(status_code=422, content=jsonable_encoder(payload))

    application.include_router(system_router, prefix="/api/v1")
    application.include_router(projects_router, prefix="/api/v1")
    application.include_router(playlists_router, prefix="/api/v1")
    application.include_router(effects_router, prefix="/api/v1")
    application.include_router(preview_router, prefix="/api/v1")
    application.include_router(render_router, prefix="/api/v1")

    dist_dir = settings.frontend_dist_dir.resolve()
    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    index_file = dist_dir / "index.html"
    if index_file.is_file():

        @application.get("/", include_in_schema=False)
        async def serve_spa_root() -> FileResponse:
            return FileResponse(path=str(index_file), media_type="text/html")

    return application


app = create_app()
