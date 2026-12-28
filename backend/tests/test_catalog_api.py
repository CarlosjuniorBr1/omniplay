"""Etapas 5-7: catálogo, progresso, busca, downloads, materiais e entrega do frontend."""
import time

import pytest
from fastapi.testclient import TestClient

from app.api import web
from app.api.deps import require_client
from app.config import get_settings
from app.db import session_scope
from app.services.indexer import apply_records
from app.services.records import MessageRecord
from app.services.storage import video_extension
from app.services.streaming import TelegramStreamer
from tests.test_streaming import DATA, SIZE, FakeTG

INDEX = "= 001 - Comece\n#F0001\n\n= 004 - Encontros\n#F0002 ... #F0004\n\n= 005 - Vazio\n#F0099"


def cap(tag, mod, sub, num, title):
    return f"#{tag} aula\n\n{mod}\n={sub}\n=={num:03d} - {title} - Indexado por @X"


def video(mid, text):
    return MessageRecord(mid, text, "video", duration=100, size=SIZE, mime_type="video/mp4", file_name="a.mp4")


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.setenv("TG_API_ID", "0")
    monkeypatch.setenv("TG_API_HASH", "")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    from app.main import app

    with TestClient(app) as c:
        tg = FakeTG()
        app.state.streamer = app.state.downloads.streamer = TelegramStreamer(tg)
        app.dependency_overrides[require_client] = lambda: tg.client
        with session_scope() as s:
            apply_records(s, [
                MessageRecord(1, INDEX, "text"),
                video(2, cap("F0001", "001 - Comece", "001 - Início", 1, "Boas-vindas")),
                # fora de ordem no canal; submódulo 2 vem antes do 1 pela hashtag
                video(3, cap("F0004", "004 - Encontros", "001 - Extra", 1, "Última")),
                video(4, cap("F0002", "004 - Encontros", "002 - Azure", 1, "Solução na Azure")),
                video(5, cap("F0003", "004 - Encontros", "002 - Azure", 2, "Integração")),
                video(6, "vídeo solto"),
                MessageRecord(7, "#F0002", "document", size=SIZE, mime_type="application/pdf", file_name="slides ção.pdf"),
            ])
        c.app_state = app.state
        yield c, tmp_path
        app.dependency_overrides.clear()
    get_settings.cache_clear()


def by_tag(c):
    return {le["hashtag"]: le for m in c.get("/api/modules").json() for sub in m["submodules"] for le in sub["lessons"]}


def test_modules_tree_and_order(api):
    c, _ = api
    mods = c.get("/api/modules").json()
    assert [(m["number"], m["lessons_total"]) for m in mods] == [(1, 1), (4, 3), (5, 0), (-1, 1)]
    subs = mods[1]["submodules"]
    assert [s["name"] for s in subs] == ["Azure", "Extra"]
    assert [le["hashtag"] for s in subs for le in s["lessons"]] == ["F0002", "F0003", "F0004"]


def test_detail_navigation_siblings_materials(api):
    c, _ = api
    ids = {t: le["id"] for t, le in by_tag(c).items()}
    d = c.get(f"/api/lessons/{ids['F0002']}").json()
    assert d["previous"]["hashtag"] == "F0001" and d["next"]["hashtag"] == "F0003"
    assert [x["hashtag"] for x in d["siblings"]] == ["F0002", "F0003"]
    assert d["materials"][0]["file_name"] == "slides ção.pdf"
    assert c.get(f"/api/lessons/{ids['F0001']}").json()["previous"] is None
    assert c.get(f"/api/lessons/{ids[None]}").json()["next"] is None
    assert c.get("/api/lessons/999").status_code == 404

    r = c.get(f"/api/materials/{d['materials'][0]['id']}/download")
    assert r.content == DATA and "slides%20%C3%A7%C3%A3o.pdf" in r.headers["content-disposition"]


def test_progress_flow(api):
    c, _ = api
    ids = {t: le["id"] for t, le in by_tag(c).items()}
    put = lambda t, pos: c.put(f"/api/lessons/{ids[t]}/progress", json={"position_seconds": pos, "duration": 100})  # noqa: E731
    assert put("F0002", 30).json()["completed"] is False
    put("F0003", 10)
    assert [x["hashtag"] for x in c.get("/api/continue-watching").json()] == ["F0003", "F0002"]
    put("F0002", 40)
    cont = c.get("/api/continue-watching").json()
    assert [x["hashtag"] for x in cont] == ["F0002", "F0003"] and cont[0]["percent"] == 40

    assert put("F0002", 90).json()["completed"] is True
    assert put("F0002", 5).json()["completed"] is True      # rever não desconclui
    assert [x["hashtag"] for x in c.get("/api/continue-watching").json()] == ["F0003"]
    assert c.get("/api/modules").json()[1]["percent"] == 33

    c.put(f"/api/lessons/{ids['F0002']}/completed", json={"completed": False})
    le = by_tag(c)["F0002"]
    assert le["completed"] is False and le["position_seconds"] == 0
    c.put(f"/api/lessons/{ids['F0004']}/completed", json={"completed": True})
    assert by_tag(c)["F0004"]["percent"] == 100
    assert c.put(f"/api/lessons/{ids['F0002']}/progress", json={"position_seconds": -1}).status_code == 422
    assert c.put("/api/lessons/999/progress", json={"position_seconds": 1}).status_code == 404


def test_search_ignores_accents_and_case(api):
    c, _ = api
    find = lambda q: [x["hashtag"] for x in c.get("/api/search", params={"q": q}).json()]  # noqa: E731
    assert find("SOLUCAO azure") == ["F0002"]
    assert find("#f0003") == ["F0003"]
    assert find("  ") == [] and find("inexistente") == []


def wait(c, lesson_id, states):
    for _ in range(200):
        job = next((j for j in c.get("/api/downloads").json()["items"] if j["lesson_id"] == lesson_id), None)
        if job and job["state"] in states:
            return job
        time.sleep(0.02)
    raise AssertionError(f"timeout: {job}")


def test_download_resume_and_remove(api):
    c, tmp = api
    lid = by_tag(c)["F0001"]["id"]
    part = tmp / "videos" / "2.mp4.part"
    part.write_bytes(DATA[:1_000_001])                     # sobra de um download interrompido
    assert c.post(f"/api/lessons/{lid}/download").status_code == 202
    wait(c, lid, {"done"})
    assert (tmp / "videos" / "2.mp4").read_bytes() == DATA and not part.exists()
    assert by_tag(c)["F0001"]["offline"] is True
    c.delete(f"/api/lessons/{lid}/download")
    assert list((tmp / "videos").iterdir()) == []
    assert by_tag(c)["F0001"]["offline"] is False


def test_download_module_respects_limit(api):
    c, tmp = api
    c.app_state.downloads.limit_bytes = int(SIZE * 1.5)
    assert c.post("/api/modules/4/download").status_code == 202
    les = by_tag(c)
    wait(c, les["F0002"]["id"], {"done"})
    assert "Limite" in wait(c, les["F0004"]["id"], {"error"})["error"]
    assert [p.name for p in (tmp / "videos").iterdir()] == ["4.mp4"]
    assert c.post("/api/modules/77/download").status_code == 404


def test_stream_without_login_is_503(api):
    from app.telegram.client import TelegramManager
    c, _ = api
    c.app_state.streamer = TelegramStreamer(TelegramManager(get_settings()))
    assert c.get("/api/lessons/1/stream").status_code == 503


@pytest.mark.parametrize("name,ext", [("a.MKV", ".mkv"), ("x./../../fora", ".mp4"), ("x.part", ".mp4"), (None, ".mp4")])
def test_video_extension_is_safe(name, ext):
    assert video_extension("video/mp4", name) == ext


def test_spa_fallback(api, monkeypatch, tmp_path):
    c, _ = api
    dist = tmp_path / "dist"
    dist.mkdir()
    monkeypatch.setattr(web, "DIST", dist)
    assert c.get("/").status_code == 503
    (dist / "index.html").write_text("SPA")
    (dist / "main.js").write_text("1")
    (tmp_path / "segredo.txt").write_text("x")
    assert c.get("/watch/3").text == "SPA"
    assert c.get("/main.js").headers["content-type"].startswith("text/javascript")
    assert c.get("/%2e%2e/segredo.txt").text == "SPA"
    assert c.get("/api/nada").status_code == 404
