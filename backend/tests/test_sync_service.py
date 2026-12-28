"""SyncService com um cliente Telethon falso (inclui FloodWait e thumbnails)."""
import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from telethon.errors import FloodWaitError

from app.config import Settings
from app.db import Lesson, init_db, session_scope
from app.services import sync as sync_mod
from app.services.sync import SyncService

INDEX = "= 001 - Comece por aqui\n#F0001 #F0002"


def fake_msg(mid, text, video=False, thumbs=True):
    if not video:
        return SimpleNamespace(id=mid, message=text, media=None, file=None, video=None, document=None)
    doc = SimpleNamespace(thumbs=[object()] if thumbs else [], video_thumbs=None)
    f = SimpleNamespace(mime_type="video/mp4", duration=120, size=1234, name=f"{mid}.mp4")
    return SimpleNamespace(id=mid, message=text, media=object(), file=f, video=doc, document=doc)


class FakeClient:
    def __init__(self, msgs, flood_once_at=None):
        self.msgs = msgs
        self.flood_once_at = flood_once_at
        self.min_ids = []

    async def get_messages(self, channel, limit=None, ids=None):
        if ids is not None:
            return [m for m in self.msgs if m.id in ids]
        return SimpleNamespace(total=len(self.msgs))

    async def iter_messages(self, channel, min_id=0, reverse=True):
        self.min_ids.append(min_id)
        for m in sorted(self.msgs, key=lambda m: m.id):
            if m.id <= min_id:
                continue
            if self.flood_once_at == m.id:
                self.flood_once_at = None
                raise FloodWaitError(request=None, capture=3)
            yield m

    async def download_media(self, msg, file, thumb=None):
        Path(file).write_bytes(b"\xff\xd8jpeg")
        return file


class FakeTG:
    def __init__(self, client):
        self.client = client

    def require_client(self):
        return self.client

    async def get_channel(self):
        return SimpleNamespace(id=123)


@pytest.fixture
def env(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, data_dir=str(tmp_path))
    settings.ensure_dirs()
    init_db(":memory:")
    monkeypatch.setattr(sync_mod.utils, "get_peer_id", lambda ch: -100123)
    monkeypatch.setattr(sync_mod.utils, "get_display_name", lambda ch: "Canal Teste")
    sleeps = []

    async def fake_sleep(sec):
        sleeps.append(sec)

    monkeypatch.setattr(sync_mod.asyncio, "sleep", fake_sleep)
    return settings, sleeps


def test_sync_with_floodwait_and_thumbs(env):
    settings, sleeps = env
    client = FakeClient([
        fake_msg(1, INDEX),
        fake_msg(2, "#F0001 aula\n\n001 - Comece por aqui\n=001 - Intro\n==001 - Olá", video=True),
        fake_msg(3, "#F0002 aula\n\n001 - Comece por aqui\n=001 - Intro\n==002 - Tchau", video=True),
    ], flood_once_at=3)
    svc = SyncService(FakeTG(client), settings)
    result = asyncio.run(svc.run())

    assert sleeps == [4]                      # esperou o FloodWait (3s + 1)
    assert client.min_ids == [0, 2]           # retomou de onde parou
    assert result["report"]["lessons_created"] == 2
    assert result["thumbs_downloaded"] == 2
    assert (settings.thumbs_path / "2.jpg").exists()
    assert svc.status["phase"] == "done"

    # incremental: nada novo
    client.msgs.append(fake_msg(4, "#F0003\nExtra", video=True, thumbs=False))
    result = asyncio.run(svc.run())
    assert client.min_ids[-1] == 3
    assert result["report"]["messages_seen"] == 1
    with session_scope() as s:
        assert s.query(Lesson).count() == 3


def test_sync_error_sets_status(env):
    settings, _ = env

    class Broken(FakeTG):
        async def get_channel(self):
            raise RuntimeError("TG_CHANNEL não configurado")

    svc = SyncService(Broken(FakeClient([])), settings)
    with pytest.raises(RuntimeError):
        asyncio.run(svc.run())
    assert svc.status["phase"] == "error" and "TG_CHANNEL" in svc.status["error"]
