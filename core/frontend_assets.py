"""Entrega do frontend empacotado sem interferir nas rotas da API."""

from __future__ import annotations

import os
import re
from pathlib import Path

from fastapi import FastAPI, Request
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


# Rotas da SPA (frontend/src/App.tsx). Várias coincidem com rotas GET
# da API na raiz (/robots, /agents, /executions...). Ao recarregar a
# página (F5) o navegador pede esse endereço ao Lion, e a API respondia
# JSON no lugar da tela. A navegação do navegador pede text/html; o
# cliente da API (axios), o Cheetah e integrações pedem JSON e seguem
# recebendo a API sem mudança.
SPA_NAVIGATION_PATHS = re.compile(
    r"^/(?:"
    r"|login|agents|devices|automations(?:/.*)?|development|development/[^/]+/studio"
    r"|robots|executions|history|schedules|logs|vault|variables|roles|users|settings|templates"
    r"|component-lab|agentes|baboon(?:/mcp|/assistentes)?"
    r")/?$"
)


def is_spa_navigation(request: Request) -> bool:
    if request.method not in {"GET", "HEAD"}:
        return False
    if "text/html" not in request.headers.get("accept", "").lower():
        return False
    return bool(SPA_NAVIGATION_PATHS.match(request.url.path))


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

    @app.middleware("http")
    async def spa_navigation(request: Request, call_next):  # type: ignore[no-untyped-def]
        if is_spa_navigation(request):
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})
        return await call_next(request)

    @app.get("/{spa_path:path}", include_in_schema=False)
    async def packaged_spa(spa_path: str):
        candidate = (dist / spa_path).resolve()
        if candidate.is_relative_to(dist) and candidate.is_file():
            return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return dist
