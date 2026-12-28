"""Criação do cliente Telethon, resolução do canal e gerenciador compartilhado."""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass

from telethon import TelegramClient, utils
from telethon.tl import types
from telethon.tl.functions.messages import CheckChatInviteRequest

from app.config import Settings

log = logging.getLogger(__name__)

_INVITE_RE = re.compile(r"(?:https?://)?(?:t|telegram)\.me/(?:\+|joinchat/)([\w-]+)", re.I)
_PUBLIC_LINK_RE = re.compile(r"(?:https?://)?(?:t|telegram)\.me/([A-Za-z0-9_]{4,})/?$", re.I)
_NUMERIC_RE = re.compile(r"^-?\d+$")


def build_client(settings: Settings) -> TelegramClient:
    settings.require_telegram_credentials()
    settings.ensure_dirs()
    return TelegramClient(
        str(settings.session_path),
        settings.tg_api_id,
        settings.tg_api_hash,
        device_model="Telegram Course Player",
        app_version="0.1",
        flood_sleep_threshold=60,  # FloodWait curtos são esperados automaticamente
    )


@dataclass
class DialogInfo:
    id: int
    title: str
    kind: str
    username: str | None
    unread: int


def _kind(entity: object) -> str:
    if isinstance(entity, types.Channel):
        return "channel" if entity.broadcast else "supergroup"
    if isinstance(entity, types.Chat):
        return "group"
    if isinstance(entity, types.User):
        return "bot" if entity.bot else "user"
    return type(entity).__name__.lower()


async def list_dialogs(
    client: TelegramClient, limit: int | None = None, only_channels: bool = False
) -> list[DialogInfo]:
    out: list[DialogInfo] = []
    async for d in client.iter_dialogs(limit=limit):
        kind = _kind(d.entity)
        if only_channels and kind not in ("channel", "supergroup"):
            continue
        out.append(
            DialogInfo(
                id=d.id,  # ID "marcado" (canais: -100xxxxxxxxxx), aceito em TG_CHANNEL
                title=d.name or "(sem título)",
                kind=kind,
                username=getattr(d.entity, "username", None),
                unread=d.unread_count,
            )
        )
    return out


async def resolve_channel(client: TelegramClient, ref: str) -> types.Channel | types.Chat:
    """Resolve TG_CHANNEL (@username, link público, link de convite ou ID numérico)."""
    ref = ref.strip()

    if m := _INVITE_RE.search(ref):
        invite = await client(CheckChatInviteRequest(m.group(1)))
        if isinstance(invite, (types.ChatInviteAlready, types.ChatInvitePeek)):
            return invite.chat
        raise ValueError(
            "Link de convite válido, mas você ainda não é membro desse canal. "
            "Entre no canal pelo app do Telegram e tente de novo."
        )

    if _NUMERIC_RE.match(ref):
        peer_id = int(ref)
        try:
            return await client.get_entity(peer_id)
        except ValueError:
            # Entidade ainda não está no cache da sessão: procura nos diálogos.
            async for d in client.iter_dialogs():
                if d.id == peer_id or utils.get_peer_id(d.entity, add_mark=False) == abs(peer_id):
                    return d.entity
            raise ValueError(f"Canal com ID {peer_id} não encontrado nos seus diálogos.")

    if m := _PUBLIC_LINK_RE.match(ref):
        ref = m.group(1)
    entity = await client.get_entity(ref)
    if not isinstance(entity, (types.Channel, types.Chat)):
        raise ValueError(f"{ref!r} não é um canal/grupo (é {_kind(entity)}).")
    return entity


class TelegramManager:
    """Conexão Telethon única, compartilhada pela aplicação (aberta no lifespan)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client: TelegramClient | None = None
        self.authorized = False
        self.me: types.User | None = None
        self._channel: types.Channel | types.Chat | None = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        if not self.settings.tg_api_id or not self.settings.tg_api_hash:
            log.warning("TG_API_ID/TG_API_HASH ausentes no .env: endpoints do Telegram ficarão indisponíveis.")
            return
        self.client = build_client(self.settings)
        await self.client.connect()
        self.authorized = await self.client.is_user_authorized()
        if not self.authorized:
            log.warning("Sessão do Telegram não autorizada. Rode primeiro:  python -m app.login")
            return
        self.me = await self.client.get_me()
        log.info("Conectado ao Telegram como %s (id=%s)", utils.get_display_name(self.me), self.me.id)

    async def stop(self) -> None:
        if self.client is not None:
            await self.client.disconnect()
            log.info("Conexão com o Telegram encerrada.")

    def require_client(self) -> TelegramClient:
        if self.client is None or not self.authorized:
            raise RuntimeError("Telegram não conectado/autorizado. Rode `python -m app.login`.")
        return self.client

    async def get_channel(self) -> types.Channel | types.Chat:
        client = self.require_client()
        if not self.settings.tg_channel:
            raise RuntimeError("TG_CHANNEL não configurado no .env. Use `python -m app.dialogs` para descobrir o ID.")
        async with self._lock:
            if self._channel is None:
                self._channel = await resolve_channel(client, self.settings.tg_channel)
                log.info("Canal do curso: %s (id=%s)", utils.get_display_name(self._channel),
                         utils.get_peer_id(self._channel))
            return self._channel
