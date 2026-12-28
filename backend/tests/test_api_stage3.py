from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import session_scope
from app.services.indexer import apply_records
from app.services.records import MessageRecord


def test_thumb_placeholder_and_summary(monkeypatch, tmp_path):
    monkeypatch.setenv("TG_API_ID", "0")
    monkeypatch.setenv("TG_API_HASH", "")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    from app.main import app

    with TestClient(app) as c:
        with session_scope() as s:
            apply_records(s, [
                MessageRecord(1, "= 001 - Comece por aqui\n#F0001 #F0002", "text"),
                MessageRecord(2, "#F0001 aula\n\n001 - Comece por aqui\n=001 - X\n==001 - Olá & bem-vindo",
                              "video", has_thumb=False),
                MessageRecord(3, "#F0002\nOutra", "video", has_thumb=False),
            ])
        r = c.get("/api/lessons/1/thumb")
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
        assert "Olá &amp; bem-vindo" in r.text and "Comece por aqui" in r.text

        (tmp_path / "thumbs" / "3.jpg").write_bytes(b"\xff\xd8jpeg")
        r = c.get("/api/lessons/2/thumb")
        assert r.headers["content-type"] == "image/jpeg" and r.content == b"\xff\xd8jpeg"

        assert c.get("/api/lessons/999/thumb").status_code == 404

        summ = c.get("/api/sync/summary").json()
        assert summ["summary"]["lessons_total"] == 2 and summ["last_message_id"] == 3
        assert c.get("/api/sync/status").json() == {"phase": "idle"}
        assert c.post("/api/sync").status_code == 503      # sem login
    get_settings.cache_clear()
