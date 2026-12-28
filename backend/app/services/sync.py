"""Sincronização do canal: coleta mensagens (incremental), indexa no SQLite e baixa thumbnails."""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from telethon import utils
from telethon.errors import FloodWaitError

from app.config import Settings
from app.db import Lesson, session_scope
from app.telegram.client import TelegramManager

from .indexer import SyncReport, apply_records, get_state, set_state, summarize
from .records import record_from_message
from .thumbs import download_thumb, thumb_path

log = logging.getLogger(__name__)


class SyncAlreadyRunning(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(UTC).isoformat()


class SyncService:
    def __init__(self, tg: TelegramManager, settings: Settings) -> None:
        self.tg = tg
        self.settings = settings
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self.status: dict[str, Any] = {"phase": "idle"}

    @property
    def running(self) -> bool:
        return self._lock.locked()

    def start_background(self, full: bool = False) -> None:
        if self.running:
            raise SyncAlreadyRunning("Já existe uma sincronização em andamento.")
        self._task = asyncio.create_task(self._run_safe(full))

    async def _run_safe(self, full: bool) -> None:
        try:
            await self.run(full)
        except Exception:  # noqa: BLE001 - já registrado em status/log
            pass

    async def run(self, full: bool = False) -> dict:
        if self.running:
            raise SyncAlreadyRunning("Já existe uma sincronização em andamento.")
        async with self._lock:
            self.status = {"phase": "starting", "full": full, "started_at": _now(), "processed": 0,
                           "total": None, "thumbs_done": 0, "thumbs_total": 0}
            try:
                result = await self._run(full)
                self.status.update(phase="done", finished_at=_now(), result=result)
                return result
            except Exception as exc:
                log.exception("Sincronização falhou")
                self.status.update(phase="error", finished_at=_now(), error=str(exc))
                raise

    # ------------------------------------------------------------------
    async def _run(self, full: bool) -> dict:
        client = self.tg.require_client()
        channel = await self.tg.get_channel()
        channel_id = str(utils.get_peer_id(channel))

        with session_scope() as s:
            stored_channel = get_state(s, "channel_id")
            last_id = int(get_state(s, "last_message_id", "0") or 0)
        if stored_channel and stored_channel != channel_id:
            log.warning("TG_CHANNEL mudou (%s -> %s): fazendo sync completo.", stored_channel, channel_id)
            full = True
        min_id = 0 if full else last_id
        log.info("Sincronizando %s (%s) a partir da msg %s",
                 utils.get_display_name(channel), "completo" if full else "incremental", min_id)

        # 1) coleta
        self.status["phase"] = "collecting"
        if min_id == 0:
            try:  # só para a barra de progresso
                self.status["total"] = (await client.get_messages(channel, limit=0)).total
            except Exception:  # noqa: BLE001
                pass
        messages = await self._collect(client, channel, min_id)
        log.info("%d mensagem(ns) nova(s) coletada(s)", len(messages))

        # 2) indexação
        self.status["phase"] = "indexing"
        records = [record_from_message(m) for m in messages]
        with session_scope() as s:
            report: SyncReport = apply_records(s, records)
            set_state(s, "channel_id", channel_id)

        # 3) thumbnails
        self.status["phase"] = "thumbs"
        thumbs = await self._download_thumbs(client, channel, {m.id: m for m in messages})

        with session_scope() as s:
            summary = summarize(s)
            result = {"report": report.to_dict(), "summary": summary, "thumbs_downloaded": thumbs}
            set_state(s, "last_report", json.dumps(result, ensure_ascii=False))
            set_state(s, "last_sync_at", _now())
        return result

    async def _collect(self, client, channel, min_id: int) -> list:  # noqa: ANN001
        messages: list = []
        cursor = min_id
        while True:
            try:
                async for msg in client.iter_messages(channel, min_id=cursor, reverse=True):
                    messages.append(msg)
                    cursor = msg.id
                    self.status["processed"] = len(messages)
                return messages
            except FloodWaitError as e:
                log.warning("FloodWait: o Telegram pediu %ss de espera. Aguardando e continuando da msg %s...",
                            e.seconds, cursor)
                self.status["flood_wait_until"] = e.seconds
                await asyncio.sleep(e.seconds + 1)
                self.status.pop("flood_wait_until", None)

    async def _download_thumbs(self, client, channel, by_id: dict[int, Any]) -> int:  # noqa: ANN001
        thumbs_dir = self.settings.thumbs_path
        thumbs_dir.mkdir(parents=True, exist_ok=True)
        with session_scope() as s:
            ids = [mid for mid in s.scalars(select(Lesson.message_id).where(Lesson.has_thumb))
                   if not thumb_path(thumbs_dir, mid).exists()]
        self.status.update(thumbs_total=len(ids), thumbs_done=0)
        if not ids:
            return 0

        # Mensagens que não vieram neste lote (ex.: sync anterior interrompido) são buscadas em blocos.
        missing = [i for i in ids if i not in by_id]
        for start in range(0, len(missing), 100):
            chunk = missing[start:start + 100]
            for msg in await client.get_messages(channel, ids=chunk):
                if msg is not None:
                    by_id[msg.id] = msg

        done = 0
        for mid in ids:
            msg = by_id.get(mid)
            if msg is None:
                continue
            while True:
                try:
                    if await download_thumb(client, msg, thumb_path(thumbs_dir, mid)):
                        done += 1
                    break
                except FloodWaitError as e:
                    log.warning("FloodWait em thumbnails: aguardando %ss", e.seconds)
                    await asyncio.sleep(e.seconds + 1)
            self.status["thumbs_done"] += 1
        log.info("%d thumbnail(s) baixada(s)", done)
        return done


def format_summary(result: dict) -> str:
    """Texto do resumo para o terminal."""
    rep, summ = result["report"], result["summary"]
    lines = [
        "",
        "=" * 70,
        f"Mensagens lidas: {rep['messages_seen']}   índices: {rep['index_messages']}   "
        f"aulas novas: {rep['lessons_created']}   atualizadas: {rep['lessons_updated']}   "
        f"materiais: {rep['materials']}   ignoradas: {rep['ignored']}",
        f"Thumbnails baixadas: {result.get('thumbs_downloaded', 0)}",
        "-" * 70,
        f"{len(summ['modules'])} módulo(s), {summ['lessons_total']} aula(s):",
    ]
    for m in summ["modules"]:
        flag = "" if m["in_index"] else "  (fora do índice)"
        lines.append(f"  {m['number']:03d} - {m['name']:<50} {m['lessons']:>4} aula(s){flag}")
    if summ["lessons_without_module"]:
        lines.append(f"  ??? - Sem módulo{'':<41} {summ['lessons_without_module']:>4} aula(s)")
    if summ["missing_from_channel"]:
        miss = summ["missing_from_channel"]
        shown = ", ".join(miss[:15]) + (" ..." if len(miss) > 15 else "")
        lines.append(f"No índice mas sem vídeo no canal ({len(miss)}): {shown}")
    un = rep["unmatched"]
    lines.append("-" * 70)
    lines.append(f"Mensagens sem match no padrão: {len(un)}")
    for u in un[:50]:
        lines.append(f"  msg {u['message_id']:>6} {u['hashtag'] or '-':<7} {'; '.join(u['problems'])}  «{u['preview'][:60]}»")
    if len(un) > 50:
        lines.append(f"  ... e mais {len(un) - 50}")
    lines.append("=" * 70)
    return "\n".join(lines)
