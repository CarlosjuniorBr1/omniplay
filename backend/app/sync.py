"""Sincroniza o canal pelo terminal.

Uso (dentro de backend/):
    python -m app.sync          # incremental (só mensagens novas)
    python -m app.sync --full   # relê o canal inteiro

Se o servidor (app.serve) já estiver rodando, o sync é disparado nele via HTTP,
para não abrir uma segunda conexão com a mesma sessão do Telegram.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import urllib.error
import urllib.request

from app.config import get_settings
from app.db import init_db
from app.logging_setup import setup_logging
from app.services.sync import SyncService, format_summary
from app.telegram.client import TelegramManager


def _server_url() -> str:
    s = get_settings()
    return f"http://{s.api_host}:{s.api_port}"


def _server_up() -> bool:
    try:
        with urllib.request.urlopen(_server_url() + "/api/health", timeout=1.5) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


def _http(method: str, path: str) -> dict:
    req = urllib.request.Request(_server_url() + path, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise SystemExit(f"Servidor respondeu {e.code}: {body}") from e


def via_server(full: bool) -> int:
    print(f"Servidor detectado em {_server_url()}: disparando sync por lá...")
    _http("POST", f"/api/sync?full={'true' if full else 'false'}")
    last = None
    while True:
        st = _http("GET", "/api/sync/status")
        line = f"  fase={st.get('phase')} mensagens={st.get('processed', 0)}/{st.get('total') or '?'} " \
               f"thumbs={st.get('thumbs_done', 0)}/{st.get('thumbs_total', 0)}"
        if line != last:
            print(line)
            last = line
        if st.get("phase") == "done":
            print(format_summary(st["result"]))
            return 0
        if st.get("phase") == "error":
            print(f"Erro: {st.get('error')}", file=sys.stderr)
            return 1
        time.sleep(1)


async def direct(full: bool) -> int:
    settings = get_settings()
    settings.ensure_dirs()
    init_db(settings.db_path)
    tg = TelegramManager(settings)
    await tg.start()
    try:
        if not tg.authorized:
            print("Sessão não autorizada. Rode primeiro:  python -m app.login", file=sys.stderr)
            return 1
        result = await SyncService(tg, settings).run(full=full)
        print(format_summary(result))
        return 0
    finally:
        await tg.stop()


def main() -> int:
    p = argparse.ArgumentParser(description="Sincroniza o canal do curso")
    p.add_argument("--full", action="store_true", help="reler o canal inteiro (não só o que é novo)")
    args = p.parse_args()
    setup_logging(get_settings().log_level)
    if _server_up():
        return via_server(args.full)
    return asyncio.run(direct(args.full))


if __name__ == "__main__":
    raise SystemExit(main())
