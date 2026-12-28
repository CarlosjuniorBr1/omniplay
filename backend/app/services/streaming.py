"""Streaming de vídeos do Telegram com suporte a HTTP Range.

Regras do upload.getFile (MTProto):
  * offset múltiplo de 4096, limit múltiplo de 4096, 1 MB divisível por limit;
  * um pedido não pode atravessar uma fronteira de 1 MB.
Usando blocos de 512 KB e alinhando o offset PARA BAIXO num múltiplo de 512 KB, todas as
regras valem; os bytes excedentes no início do primeiro bloco são descartados.
"""
from __future__ import annotations

import asyncio
import logging
import mimetypes
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import NamedTuple

from telethon.errors import FilerefUpgradeNeededError, FileReferenceExpiredError, FloodWaitError

log = logging.getLogger(__name__)

CHUNK = 512 * 1024          # tamanho de cada pedido ao Telegram
MESSAGE_TTL = 30 * 60       # reaproveita a Message (e a file_reference) por até 30 min
DISK_READ = 1024 * 1024


class ByteRange(NamedTuple):
    start: int
    end: int  # inclusivo

    @property
    def length(self) -> int:
        return self.end - self.start + 1


class RangeNotSatisfiable(Exception):
    pass


def parse_range(header: str | None, size: int) -> ByteRange | None:
    """Interpreta 'bytes=a-b', 'bytes=a-' e 'bytes=-n'. Só o primeiro intervalo é usado.

    Retorna None se não houver header (ou se não for 'bytes'), e levanta
    RangeNotSatisfiable se o intervalo estiver fora do arquivo.
    """
    if not header:
        return None
    unit, _, spec = header.strip().partition("=")
    if unit.strip().lower() != "bytes" or not spec:
        return None
    first = spec.split(",")[0].strip()
    start_s, sep, end_s = first.partition("-")
    if not sep:
        raise RangeNotSatisfiable(header)
    try:
        if start_s == "":                       # sufixo: últimos N bytes
            n = int(end_s)
            if n <= 0:
                raise RangeNotSatisfiable(header)
            return ByteRange(max(0, size - n), size - 1)
        start = int(start_s)
        end = int(end_s) if end_s else size - 1
    except ValueError as exc:
        raise RangeNotSatisfiable(header) from exc
    if start < 0 or start >= size or end < start:
        raise RangeNotSatisfiable(header)
    return ByteRange(start, min(end, size - 1))


def guess_mime(mime: str | None, file_name: str | None) -> str:
    if mime:
        return mime
    if file_name and (g := mimetypes.guess_type(file_name)[0]):
        return g
    return "video/mp4"


# ------------------------------------------------------------------ disco
async def iter_file_range(path: Path, start: int, end: int) -> AsyncIterator[bytes]:
    remaining = end - start + 1
    with path.open("rb") as f:
        f.seek(start)
        while remaining > 0:
            data = await asyncio.to_thread(f.read, min(DISK_READ, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data


# ------------------------------------------------------------------ Telegram
class TelegramStreamer:
    """Lê intervalos de bytes de um vídeo direto do Telegram."""

    def __init__(self, tg) -> None:  # noqa: ANN001 - TelegramManager
        self.tg = tg
        self._messages: dict[int, tuple[object, float]] = {}

    async def get_message(self, message_id: int, refresh: bool = False):  # noqa: ANN201
        cached = self._messages.get(message_id)
        if cached and not refresh and time.monotonic() - cached[1] < MESSAGE_TTL:
            return cached[0]
        client = self.tg.require_client()
        channel = await self.tg.get_channel()
        msg = await client.get_messages(channel, ids=message_id)
        if msg is None or msg.document is None:
            raise LookupError(f"Mensagem {message_id} não existe mais ou não tem arquivo.")
        self._messages[message_id] = (msg, time.monotonic())
        return msg

    async def file_size(self, message_id: int) -> int:
        return (await self.get_message(message_id)).document.size

    async def iter_range(self, message_id: int, start: int, end: int) -> AsyncIterator[bytes]:
        client = self.tg.require_client()
        pos = start
        refreshes = 0
        while pos <= end:
            msg = await self.get_message(message_id, refresh=refreshes > 0)
            aligned = pos - pos % CHUNK
            skip = pos - aligned
            n_chunks = -(-(end + 1 - aligned) // CHUNK)
            it = client.iter_download(msg.document, offset=aligned, request_size=CHUNK,
                                      limit=n_chunks, file_size=msg.document.size)
            got_data = False
            try:
                async for chunk in it:
                    data = memoryview(chunk)
                    if skip:
                        data, skip = data[skip:], 0
                    remaining = end + 1 - pos
                    if len(data) > remaining:
                        data = data[:remaining]
                    if not len(data):
                        continue
                    got_data = True
                    yield bytes(data)
                    pos += len(data)
                    if pos > end:
                        break
                if pos <= end and not got_data:
                    log.warning("Telegram encerrou o arquivo antes do esperado (msg %s, pos %s)", message_id, pos)
                    return
            except (FileReferenceExpiredError, FilerefUpgradeNeededError):
                refreshes += 1
                if refreshes > 2:
                    raise
                log.info("file_reference expirada (msg %s); buscando a mensagem de novo", message_id)
            except FloodWaitError as e:
                log.warning("FloodWait no streaming: aguardando %ss", e.seconds)
                await asyncio.sleep(e.seconds + 1)
            finally:
                close = getattr(it, "close", None)
                if close is not None:
                    await close()
