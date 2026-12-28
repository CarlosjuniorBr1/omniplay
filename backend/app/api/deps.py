from __future__ import annotations

from fastapi import HTTPException, Request
from telethon import TelegramClient

from app.telegram.client import TelegramManager


def get_tg(request: Request) -> TelegramManager:
    return request.app.state.tg


def require_client(request: Request) -> TelegramClient:
    tg: TelegramManager = request.app.state.tg
    try:
        return tg.require_client()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
