from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.db import Lesson, get_session
from app.services.thumbs import download_thumb, placeholder_svg, thumb_path

router = APIRouter(prefix="/api/lessons", tags=["lessons"])
log = logging.getLogger(__name__)

_CACHE = {"Cache-Control": "public, max-age=86400"}


@router.get("/{lesson_id}/thumb")
async def lesson_thumb(lesson_id: int, request: Request, s: Session = Depends(get_session)) -> Response:
    lesson = s.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "Aula não encontrada")
    settings = request.app.state.settings
    path = thumb_path(settings.thumbs_path, lesson.message_id)

    if not path.exists() and lesson.has_thumb:
        # Ainda não baixada (ex.: sync interrompido): tenta agora, se o Telegram estiver conectado.
        tg = request.app.state.tg
        try:
            client = tg.require_client()
            channel = await tg.get_channel()
            msg = await client.get_messages(channel, ids=lesson.message_id)
            if msg is not None:
                path.parent.mkdir(parents=True, exist_ok=True)
                await download_thumb(client, msg, path)
        except Exception as exc:  # noqa: BLE001 - cai no placeholder
            log.debug("Thumb sob demanda falhou para aula %s: %s", lesson_id, exc)

    if path.exists():
        return FileResponse(path, media_type="image/jpeg", headers=_CACHE)
    module_name = lesson.module.name if lesson.module else "Curso"
    return Response(placeholder_svg(module_name, lesson.title), media_type="image/svg+xml",
                    headers={"Cache-Control": "no-cache"})
