"""Etapa 4: Range + streaming (cliente Telegram falso que valida as regras do upload.getFile)."""
import asyncio
import os
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from telethon.errors import FileReferenceExpiredError

from app.config import get_settings
from app.db import session_scope
from app.services.indexer import apply_records
from app.services.records import MessageRecord
from app.services.streaming import CHUNK, ByteRange, RangeNotSatisfiable, TelegramStreamer, parse_range

MB = 1024 * 1024
SIZE = 3 * MB + 12345          # tamanho "quebrado" de propósito
DATA = os.urandom(SIZE)


# ------------------------------------------------------------------ parse_range
@pytest.mark.parametrize("header,expected", [
    ("bytes=0-99", ByteRange(0, 99)),
    ("bytes=0-1023", ByteRange(0, 999)),
    ("bytes=100-", ByteRange(100, 999)),
    ("bytes=-200", ByteRange(800, 999)),
    ("bytes=-5000", ByteRange(0, 999)),
    ("bytes=900-5000", ByteRange(900, 999)),
    ("bytes=0-0, 10-20", ByteRange(0, 0)),
    (None, None),
    ("items=0-1", None),
])
def test_parse_range(header, expected):
    assert parse_range(header, 1000) == expected


@pytest.mark.parametrize("header", ["bytes=1000-", "bytes=5-2", "bytes=abc-", "bytes=-0", "bytes=7"])
def test_parse_range_invalid(header):
    with pytest.raises(RangeNotSatisfiable):
        parse_range(header, 1000)


# ------------------------------------------------------------------ fakes
class FakeIter:
    def __init__(self, client, offset, request_size, limit):
        # Regras do MTProto upload.getFile
        assert offset % 4096 == 0, f"offset {offset} não é múltiplo de 4096"
        assert request_size % 4096 == 0 and MB % request_size == 0
        self.client, self.offset, self.size, self.left = client, offset, request_size, limit
        self.closed = False
        client.iters.append(self)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self.left == 0 or self.offset >= SIZE:
            raise StopAsyncIteration
        assert self.offset // MB == (self.offset + self.size - 1) // MB, "pedido atravessa fronteira de 1 MB"
        if self.client.expire_at is not None and self.offset >= self.client.expire_at:
            self.client.expire_at = None
            raise FileReferenceExpiredError(request=None)
        chunk = DATA[self.offset:self.offset + self.size]
        self.client.requested += len(chunk)
        self.offset += self.size
        self.left -= 1
        return chunk

    async def close(self):
        self.closed = True


class FakeClient:
    def __init__(self):
        self.iters, self.requested, self.expire_at, self.fetches = [], 0, None, 0

    def iter_download(self, doc, offset, request_size, limit, file_size):
        return FakeIter(self, offset, request_size, limit)

    async def get_messages(self, channel, ids):
        self.fetches += 1
        return SimpleNamespace(id=ids, document=SimpleNamespace(size=SIZE))


class FakeTG:
    def __init__(self):
        self.client = FakeClient()

    def require_client(self):
        return self.client

    async def get_channel(self):
        return object()


async def collect(streamer, start, end):
    return b"".join([c async for c in streamer.iter_range(7, start, end)])


@pytest.mark.parametrize("start,end", [
    (0, 1023), (0, SIZE - 1), (5, 5), (CHUNK - 1, CHUNK), (MB + 777, 2 * MB + 4095),
    (SIZE - 100, SIZE - 1), (3 * MB, SIZE - 1),
])
def test_iter_range_exact_bytes(start, end):
    tg = FakeTG()
    out = asyncio.run(collect(TelegramStreamer(tg), start, end))
    assert out == DATA[start:end + 1]
    assert all(it.closed for it in tg.client.iters)
    # nunca pede mais que (intervalo + alinhamento + 1 bloco)
    assert tg.client.requested <= (end - start + 1) + 2 * CHUNK


def test_iter_range_refreshes_expired_file_reference():
    tg = FakeTG()
    tg.client.expire_at = MB
    out = asyncio.run(collect(TelegramStreamer(tg), 100, 2 * MB))
    assert out == DATA[100:2 * MB + 1]
    assert tg.client.fetches == 2           # buscou a mensagem de novo
    assert tg.client.iters[1].offset > MB   # e continuou de onde parou


def test_message_is_cached_between_requests():
    tg = FakeTG()
    st = TelegramStreamer(tg)
    asyncio.run(collect(st, 0, 10))
    asyncio.run(collect(st, 2 * MB, 2 * MB + 10))
    assert tg.client.fetches == 1


# ------------------------------------------------------------------ endpoint
@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.setenv("TG_API_ID", "0")
    monkeypatch.setenv("TG_API_HASH", "")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    from app.main import app

    with TestClient(app) as c:
        app.state.streamer = TelegramStreamer(FakeTG())
        with session_scope() as s:
            apply_records(s, [MessageRecord(7, "#F0001\nAula", "video", size=SIZE, mime_type="video/mp4",
                                            file_name="aula.mp4")])
        yield c, tmp_path
    get_settings.cache_clear()


def test_endpoint_partial_content(api):
    c, _ = api
    r = c.get("/api/lessons/1/stream", headers={"Range": "bytes=0-1023"})
    assert r.status_code == 206
    assert r.headers["content-range"] == f"bytes 0-1023/{SIZE}"
    assert r.headers["content-length"] == "1024"
    assert r.headers["accept-ranges"] == "bytes"
    assert r.headers["content-type"] == "video/mp4"
    assert r.content == DATA[:1024]


def test_endpoint_seek_open_ended(api):
    c, _ = api
    start = 2 * MB + 333
    r = c.get("/api/lessons/1/stream", headers={"Range": f"bytes={start}-"})
    assert r.status_code == 206 and r.content == DATA[start:]
    assert r.headers["content-range"] == f"bytes {start}-{SIZE - 1}/{SIZE}"


def test_endpoint_full_and_head_and_416(api):
    c, _ = api
    r = c.get("/api/lessons/1/stream")
    assert r.status_code == 200 and r.content == DATA
    h = c.head("/api/lessons/1/stream", headers={"Range": "bytes=10-19"})
    assert h.status_code == 206 and h.headers["content-length"] == "10" and h.content == b""
    bad = c.get("/api/lessons/1/stream", headers={"Range": f"bytes={SIZE}-"})
    assert bad.status_code == 416 and bad.headers["content-range"] == f"bytes */{SIZE}"
    assert c.get("/api/lessons/99/stream").status_code == 404


def test_endpoint_serves_from_disk_cache(api):
    c, tmp = api
    local = b"conteudo-local-" * 1000
    (tmp / "videos" / "7.mp4").write_bytes(local)
    r = c.get("/api/lessons/1/stream", headers={"Range": "bytes=15-29"})
    assert r.status_code == 206 and r.content == local[15:30]
    assert r.headers["content-range"] == f"bytes 15-29/{len(local)}"
