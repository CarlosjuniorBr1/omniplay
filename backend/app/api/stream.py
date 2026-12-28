from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response, StreamingResponse

from app.db import Lesson, session_scope
from app.services.storage import video_cache_path
from app.services.streaming import (
    RangeNotSatisfiable, TelegramStreamer, guess_mime, iter_file_range, parse_range,
)

router = APIRouter(prefix="/api/lessons", tags=["stream"])
log = logging.getLogger(__name__)


@router.api_route("/{lesson_id}/stream", methods=["GET", "HEAD"])
async def stream_lesson(lesson_id: int, request: Request) -> Response:
    with session_scope() as s:  # fecha já: o stream pode durar a aula inteira
        lesson = s.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "Aula não encontrada")

    settings = request.app.state.settings
    streamer: TelegramStreamer = request.app.state.streamer
    local = video_cache_path(settings.videos_path, lesson.message_id, lesson.mime_type, lesson.file_name)

    if local.exists():
        size = local.stat().st_size
        source = "disco"
    else:
        try:
            # Busca a mensagem (fica em cache) antes de responder, para falhar com um status claro.
            size = await streamer.file_size(lesson.message_id)
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(410, str(exc)) from exc
        source = "telegram"

    try:
        rng = parse_range(request.headers.get("range"), size)
    except RangeNotSatisfiable:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"})

    start, end = (rng.start, rng.end) if rng else (0, size - 1)
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(end - start + 1),
        "Cache-Control": "no-store",
    }
    status = 200
    if rng:
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    media_type = guess_mime(lesson.mime_type, lesson.file_name)

    if request.method == "HEAD":
        return Response(status_code=status, headers=headers, media_type=media_type)

    log.debug("stream aula=%s %s bytes=%s-%s/%s", lesson_id, source, start, end, size)
    body = iter_file_range(local, start, end) if source == "disco" \
        else streamer.iter_range(lesson.message_id, start, end)
    return StreamingResponse(body, status_code=status, headers=headers, media_type=media_type)
