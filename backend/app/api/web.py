"""Serve o build do Angular na mesma origem da API (uma porta só)."""
from __future__ import annotations

import mimetypes

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response

from app.config import REPO_ROOT

# No Windows o registro às vezes mapeia .js para text/plain e o navegador recusa os módulos.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

DIST = REPO_ROOT / "frontend" / "dist" / "frontend" / "browser"
router = APIRouter(include_in_schema=False)


@router.get("/{path:path}")
def spa(path: str) -> Response:
    if path == "api" or path.startswith("api/"):
        raise HTTPException(404, "Rota não encontrada")
    root = DIST.resolve()
    file = (root / path).resolve()
    if path and file.is_relative_to(root) and file.is_file():
        return FileResponse(file)
    index = root / "index.html"
    if index.is_file():  # rotas do Angular (/watch/12, /module/4...)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return HTMLResponse("<h1>Frontend não compilado</h1><p>Rode <code>npm run build</code> em <code>frontend/</code>.</p>", 503)
