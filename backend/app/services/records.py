"""Representação leve de uma mensagem do canal (independente do Telethon, facilita testes)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Kind = Literal["text", "video", "document", "other"]


@dataclass
class MessageRecord:
    id: int
    text: str
    kind: Kind
    duration: float | None = None
    size: int | None = None
    mime_type: str | None = None
    file_name: str | None = None
    has_thumb: bool = False


def record_from_message(msg) -> MessageRecord:  # noqa: ANN001 - telethon Message
    text = msg.message or ""
    f = msg.file
    if msg.media is None or f is None:
        return MessageRecord(msg.id, text, "text" if text else "other")

    mime = f.mime_type or ""
    is_video = bool(msg.video) or mime.startswith("video/")
    doc = msg.document
    has_thumb = bool(doc and (doc.thumbs or getattr(doc, "video_thumbs", None)))
    kind: Kind = "video" if is_video else ("document" if doc is not None else "other")
    return MessageRecord(
        id=msg.id,
        text=text,
        kind=kind,
        duration=float(f.duration) if getattr(f, "duration", None) else None,
        size=f.size,
        mime_type=mime or None,
        file_name=f.name,
        has_thumb=has_thumb,
    )
