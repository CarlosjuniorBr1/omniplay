from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.catalog import get_lesson
from app.api.deps import require_client
from app.db import Lesson, get_session
from app.services.catalog import lessons_of_module
from app.services.downloads import DownloadManager

router = APIRouter(prefix="/api", tags=["downloads"])


async def _mgr(request: Request) -> DownloadManager:
    return request.app.state.downloads


# Rotas async: a fila usa asyncio e precisa rodar no event loop.
@router.get("/downloads")
async def downloads(mgr: DownloadManager = Depends(_mgr)) -> dict:
    return mgr.status()


@router.post("/lessons/{lesson_id}/download", status_code=202)
async def download_lesson(le: Lesson = Depends(get_lesson), mgr: DownloadManager = Depends(_mgr),
                          _=Depends(require_client)) -> dict:
    mgr.enqueue(le)
    return mgr.status()


@router.delete("/lessons/{lesson_id}/download")
async def remove_download(le: Lesson = Depends(get_lesson), mgr: DownloadManager = Depends(_mgr)) -> dict:
    try:
        mgr.remove(le)
    except PermissionError as exc:  # Windows: arquivo aberto pelo player
        raise HTTPException(409, "O vídeo está em uso. Feche o player e tente de novo.") from exc
    return mgr.status()


@router.post("/modules/{number}/download", status_code=202)
async def download_module(number: int, s: Session = Depends(get_session), mgr: DownloadManager = Depends(_mgr),
                          _=Depends(require_client)) -> dict:
    lessons = lessons_of_module(s, number)
    if not lessons:
        raise HTTPException(404, "Módulo não encontrado ou sem aulas")
    for le in lessons:
        mgr.enqueue(le)
    return mgr.status()
