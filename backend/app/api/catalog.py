from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import Lesson, Material, get_session, session_scope
from app.services import catalog
from app.services.streaming import TelegramStreamer

router = APIRouter(prefix="/api", tags=["catalog"])


def offline(request: Request) -> set[str]:
    return catalog.offline_files(request.app.state.settings.videos_path)


def get_lesson(lesson_id: int, s: Session = Depends(get_session)) -> Lesson:
    lesson = s.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "Aula não encontrada")
    return lesson


@router.get("/modules")
def modules(s: Session = Depends(get_session), off: set[str] = Depends(offline)) -> list[dict]:
    return catalog.list_modules(s, off)


@router.get("/continue-watching")
def continue_watching(s: Session = Depends(get_session), off: set[str] = Depends(offline)) -> list[dict]:
    return catalog.continue_watching(s, off)


@router.get("/search")
def search(q: str = Query("", max_length=200), s: Session = Depends(get_session),
           off: set[str] = Depends(offline)) -> list[dict]:
    return catalog.search(s, q, off)


@router.get("/lessons/{lesson_id}")
def lesson(lesson_id: int, s: Session = Depends(get_session), off: set[str] = Depends(offline)) -> dict:
    detail = catalog.lesson_detail(s, lesson_id, off)
    if detail is None:
        raise HTTPException(404, "Aula não encontrada")
    return detail


class ProgressIn(BaseModel):
    position_seconds: float = Field(ge=0, allow_inf_nan=False)
    duration: float | None = Field(default=None, gt=0, allow_inf_nan=False)


class CompletedIn(BaseModel):
    completed: bool


def _progress_out(p) -> dict:  # noqa: ANN001
    return {"lesson_id": p.lesson_id, "position_seconds": p.position_seconds, "duration": p.duration,
            "completed": p.completed}


# O commit é explícito porque o FastAPI encerra a dependência get_session só depois de enviar a
# resposta: sem isso, um GET logo em seguida poderia ler o valor antigo.
@router.put("/lessons/{lesson_id}/progress")
def put_progress(body: ProgressIn, le: Lesson = Depends(get_lesson), s: Session = Depends(get_session)) -> dict:
    p = catalog.save_progress(s, le, body.position_seconds, body.duration)
    s.commit()
    return _progress_out(p)


@router.put("/lessons/{lesson_id}/completed")
def put_completed(body: CompletedIn, le: Lesson = Depends(get_lesson), s: Session = Depends(get_session)) -> dict:
    p = catalog.set_completed(s, le, body.completed)
    s.commit()
    return _progress_out(p)


@router.get("/materials/{material_id}/download")
async def download_material(material_id: int, request: Request) -> StreamingResponse:
    with session_scope() as s:
        mat = s.get(Material, material_id)
    if mat is None:
        raise HTTPException(404, "Material não encontrado")
    streamer: TelegramStreamer = request.app.state.streamer
    try:
        size = await streamer.file_size(mat.message_id)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(410, str(exc)) from exc
    name = mat.file_name or f"material-{mat.message_id}"
    return StreamingResponse(
        streamer.iter_range(mat.message_id, 0, size - 1),
        media_type="application/octet-stream",
        headers={"Content-Length": str(size), "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}"},
    )
