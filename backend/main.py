"""FastAPI entrypoint for Office-Agent Chatroom Studio.

Run locally with:
    python3 -m backend.main
    # or with hot-reload during development:
    uvicorn backend.main:app --host 127.0.0.1 --port 8787 --reload
"""

from __future__ import annotations

import argparse
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from backend.api.routes import router as api_router
from backend.config import (
    DEFAULT_STUDIO_HOST,
    DEFAULT_STUDIO_PORT,
    FRONTEND_DIST,
    ensure_directories,
)
from backend.memory.store import get_store


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize runtime directories and SQLite schema on server startup."""
    ensure_directories()
    get_store().init_db()
    yield


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    app = FastAPI(
        title="Office-Agent Chatroom Studio",
        version="1.0.0",
        description=(
            "Transparent, educational AI Chatroom Studio for crafting editable, "
            "source-backed PPTX, DOCX, and XLSX deliverables."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:4173",
            "http://localhost:4173",
            "http://127.0.0.1:8787",
            "http://localhost:8787",
            "*",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)

    # Mount compiled Vite frontend assets if available
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="studio-assets")

    @app.get("/", include_in_schema=False)
    async def serve_root():
        index_html = FRONTEND_DIST / "index.html"
        if index_html.is_file():
            return FileResponse(index_html)
        return JSONResponse(
            {
                "name": "Office-Agent Chatroom Studio API",
                "status": "running",
                "frontend_built": False,
                "hint": "Run `cd frontend && npm install && npm run build` or start Vite dev server on http://127.0.0.1:5173",
                "health": "/api/health",
                "docs": "/docs",
            }
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="API endpoint not found")
        index_html = FRONTEND_DIST / "index.html"
        if not index_html.is_file():
            raise HTTPException(status_code=404, detail="Frontend bundle not built")

        dist_root = FRONTEND_DIST.resolve()
        candidate = (dist_root / full_path).resolve()
        if dist_root in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index_html)

    return app


app = create_app()


def main() -> None:
    parser = argparse.ArgumentParser(description="Start Office-Agent Chatroom Studio server.")
    parser.add_argument("--host", default=DEFAULT_STUDIO_HOST, help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_STUDIO_PORT, help="Bind port (default: 8787)")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload for development")
    args = parser.parse_args()
    uvicorn.run("backend.main:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
