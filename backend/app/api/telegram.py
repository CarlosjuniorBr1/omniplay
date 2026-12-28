from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query
from telethon import TelegramClient, utils

from app.api.deps import get_tg, require_client
from app.telegram.client import TelegramManager, list_dialogs

router = APIRouter(prefix="/api/telegram", tags=["telegram"])


@router.get("/status")
async def status(tg: TelegramManager = Depends(get_tg)) -> dict:
    me = tg.me
    return {
        "configured": bool(tg.settings.tg_api_id and tg.settings.tg_api_hash),
        "connected": bool(tg.client and tg.client.is_connected()),
        "authorized": tg.authorized,
        "user": None if me is None else {
            "id": me.id, "name": utils.get_display_name(me), "username": me.username,
        },
        "channel_configured": tg.settings.tg_channel,
    }


@router.get("/dialogs")
async def dialogs(
    only_channels: bool = Query(False, description="só canais/supergrupos"),
    limit: int | None = Query(None, ge=1, le=1000),
    client: TelegramClient = Depends(require_client),
) -> list[dict]:
    return [asdict(d) for d in await list_dialogs(client, limit=limit, only_channels=only_channels)]


@router.get("/channel")
async def channel(tg: TelegramManager = Depends(get_tg), _: TelegramClient = Depends(require_client)) -> dict:
    try:
        ch = await tg.get_channel()
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": utils.get_peer_id(ch), "title": utils.get_display_name(ch),
            "username": getattr(ch, "username", None)}
