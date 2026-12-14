"""FastAPI application factory.  Run:  uvicorn bish_api.main:app --reload"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from bish_core.transfers import TransitionError

from . import __version__
from .config import Settings
from .forecast_service import start_background
from .routes import router
from .state import build_state

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bish")


def create_app(settings: Settings | None = None, state=None) -> FastAPI:
    settings = settings or (state.settings if state is not None else Settings())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not settings.secret_from_env:
            log.warning("BISH_SECRET not set: using a random secret; sessions end on restart.")
        if app.state.bish is None:
            app.state.bish = build_state(settings)
        if settings.forecast_on_startup and app.state.bish.forecast.status == "idle":
            start_background(app.state.bish)
        yield

    app = FastAPI(title="Bish API", version=__version__, lifespan=lifespan,
                  description="Antivenom availability, redistribution and snakebite forecasting.")
    app.state.bish = state
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_credentials=False,
                       allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type"])
    # Compress responses: the map library is ~1.1 MB raw but ~0.3 MB gzipped.
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    @app.exception_handler(TransitionError)
    async def transition_error(_: Request, exc: TransitionError):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(KeyError)
    async def key_error(_: Request, exc: KeyError):
        return JSONResponse({"detail": f"Not found: {exc}"}, status_code=404)

    @app.get("/health", tags=["public"])
    def health():
        st = app.state.bish
        return {"ok": True, "version": __version__, "demo": settings.demo,
                "facilities": len(st.facilities) if st else 0,
                "forecast": st.forecast.status if st else "idle"}

    app.include_router(router)
    _mount_frontend(app)
    return app


def _mount_frontend(app: FastAPI) -> None:
    """Serve the built React app (frontend/dist) from the same origin, with SPA fallback.

    Set BISH_FRONTEND_DIST to override; skipped if the folder doesn't exist.
    """
    import mimetypes
    import os
    from pathlib import Path

    # Module scripts/workers (e.g. MapLibre's worker) must be served as JavaScript on every OS.
    mimetypes.add_type("text/javascript", ".mjs")

    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    dist = Path(os.getenv("BISH_FRONTEND_DIST") or Path(__file__).resolve().parents[2] / "frontend" / "dist")
    index = dist / "index.html"
    if not index.exists():
        return
    root = dist.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith(("api/", "docs", "openapi.json", "health")):
            raise HTTPException(404)
        target = (root / path).resolve()
        if path and target.is_file() and root in target.parents:
            # Vite puts a content hash in every file name under assets/, so the browser can keep them
            # for a year: the big map files download once, not on every visit.
            immutable = path.startswith("assets/")
            return FileResponse(target, headers={"Cache-Control": "public, max-age=31536000, immutable"}
                                if immutable else None)
        return FileResponse(index)

    log.info("Serving frontend from %s", dist)


app = create_app()
