"""Testes da etapa 1: configuração e API básica (sem rede)."""
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.telegram.client import _INVITE_RE, _NUMERIC_RE, _PUBLIC_LINK_RE


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_loopback_hosts_allowed(host):
    assert Settings(_env_file=None, api_host=host).api_host in ("127.0.0.1", "::1")


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.0.10", "example.com"])
def test_non_loopback_host_rejected(host):
    with pytest.raises(ValueError):
        Settings(_env_file=None, api_host=host)


def test_empty_channel_becomes_none():
    assert Settings(_env_file=None, tg_channel="  ").tg_channel is None


def test_channel_ref_patterns():
    assert _INVITE_RE.search("https://t.me/+AbCd_12-x").group(1) == "AbCd_12-x"
    assert _INVITE_RE.search("t.me/joinchat/XyZ").group(1) == "XyZ"
    assert _PUBLIC_LINK_RE.match("https://t.me/meucurso").group(1) == "meucurso"
    assert _NUMERIC_RE.match("-1001234567890")
    assert not _NUMERIC_RE.match("@meucurso")


def test_api_without_credentials(monkeypatch, tmp_path):
    monkeypatch.setenv("TG_API_ID", "0")
    monkeypatch.setenv("TG_API_HASH", "")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    from app.main import app

    with TestClient(app) as c:
        assert c.get("/api/health").json() == {"status": "ok"}
        st = c.get("/api/telegram/status").json()
        assert st["configured"] is False and st["authorized"] is False
        assert c.get("/api/telegram/dialogs").status_code == 503
    get_settings.cache_clear()
