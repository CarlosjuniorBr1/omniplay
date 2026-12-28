"""Lista seus diálogos para descobrir o ID do canal do curso.

Uso (dentro de backend/):
    python -m app.dialogs               # todos os diálogos
    python -m app.dialogs --channels    # só canais/supergrupos
    python -m app.dialogs --search arq  # filtra pelo título
    python -m app.dialogs --check       # testa o TG_CHANNEL do .env
"""
from __future__ import annotations

import argparse
import asyncio

from telethon import utils

from app.config import get_settings
from app.logging_setup import setup_logging
from app.telegram.client import build_client, list_dialogs, resolve_channel


async def main(args: argparse.Namespace) -> int:
    settings = get_settings()
    setup_logging(settings.log_level)
    client = build_client(settings)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            print("Sessão não autorizada. Rode primeiro:  python -m app.login")
            return 1

        if args.check:
            if not settings.tg_channel:
                print("TG_CHANNEL não está definido no .env.")
                return 1
            ch = await resolve_channel(client, settings.tg_channel)
            print(f"OK: TG_CHANNEL={settings.tg_channel!r} -> {utils.get_display_name(ch)} "
                  f"(id={utils.get_peer_id(ch)})")
            return 0

        dialogs = await list_dialogs(client, limit=args.limit, only_channels=args.channels)
        if args.search:
            needle = args.search.casefold()
            dialogs = [d for d in dialogs if needle in d.title.casefold()]

        print(f"{'ID':>16}  {'TIPO':<10}  {'USERNAME':<22}  TÍTULO")
        print("-" * 80)
        for d in dialogs:
            user = f"@{d.username}" if d.username else "-"
            print(f"{d.id:>16}  {d.kind:<10}  {user:<22}  {d.title}")
        print(f"\n{len(dialogs)} diálogo(s). Copie o ID (ou o @username) para TG_CHANNEL no .env.")
        return 0
    finally:
        await client.disconnect()


def _parse() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Lista diálogos do Telegram")
    p.add_argument("--channels", action="store_true", help="mostrar só canais e supergrupos")
    p.add_argument("--search", help="filtrar pelo título (sem diferenciar maiúsculas)")
    p.add_argument("--limit", type=int, default=None, help="máximo de diálogos a ler")
    p.add_argument("--check", action="store_true", help="validar o TG_CHANNEL configurado")
    return p.parse_args()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(_parse())))
