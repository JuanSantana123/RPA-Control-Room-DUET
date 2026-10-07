"""Entrega do frontend empacotado sem interferir nas rotas da API."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


def resolve_frontend_dist() -> Path | None:
    """Resolve somente distribuições completas, nunca o fonte de desenvolvimento."""
    configured = os.getenv("SAVANNAZ_FRONTEND_DIST", "").strip()
    candidates = (
        [Path(configured)]
        if configured
        else [
            Path(__file__).resolve().parents[1] / "frontend" / "dist",
            Path(__file__).resolve().parents[1] / "web",
        ]
    )
    for candidate in candidates:
        resolved = candidate.expanduser().resolve()
        if (resolved / "index.html").is_file() and (resolved / "assets").is_dir():
            return resolved
    return None


class ImmutableStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):  # type: ignore[no-untyped-def]
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def mount_packaged_frontend(app: FastAPI) -> Path | None:
    """Monta assets e fallback SPA por último; APIs registradas têm precedência."""
    dist = resolve_frontend_dist()
    if dist is None:
        return None

    app.mount("/assets", ImmutableStaticFiles(directory=dist / "assets"), name="frontend-assets")

    @app.get("/{spa_path:path}", include_in_schema=False)
    async def packaged_spa(spa_path: str):
        candidate = (dist / spa_path).resolve()
        if candidate.is_relative_to(dist) and candidate.is_file():
            return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return dist
