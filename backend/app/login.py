"""Login interativo no Telegram (primeira execução).

Uso (dentro de backend/):  python -m app.login

Pede telefone, código recebido no app e senha 2FA (se houver) NO TERMINAL e grava o
arquivo .session. Nada disso passa pela interface web.
"""
from __future__ import annotations

import asyncio
import getpass
import re

from telethon import utils
from telethon.errors import ApiIdInvalidError, PhoneNumberInvalidError

from app.config import get_settings
from app.logging_setup import setup_logging
from app.telegram.client import build_client, resolve_channel


async def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    if settings.tg_api_hash and not re.fullmatch(r"[0-9a-fA-F]{32}", settings.tg_api_hash):
        raise SystemExit(
            f"TG_API_HASH inválido no .env: deve ter 32 caracteres (0-9, a-f) e tem {len(settings.tg_api_hash)}. "
            "Copie de novo em https://my.telegram.org (API development tools)."
        )
    client = build_client(settings)

    def ask_phone() -> str:
        return settings.tg_phone or input("Telefone (formato internacional, ex.: +5511999999999): ").strip()

    # Não usar "async with client": ele chama start() sem argumentos e ignora os callbacks abaixo.
    try:
        await client.start(
            phone=ask_phone,
            code_callback=lambda: input("Código recebido no Telegram: ").strip(),
            password=lambda: getpass.getpass("Senha de verificação em duas etapas (2FA): "),
        )
        me = await client.get_me()
        print(f"\nOK! Logado como {utils.get_display_name(me)} (@{me.username or '-'}, id={me.id}).")
        print(f"Sessão salva em: {settings.session_path}.session")

        if settings.tg_channel:
            try:
                ch = await resolve_channel(client, settings.tg_channel)
                print(f"Canal configurado encontrado: {utils.get_display_name(ch)} (id={utils.get_peer_id(ch)})")
            except Exception as exc:  # noqa: BLE001 - só informativo
                print(f"Aviso: não consegui resolver TG_CHANNEL={settings.tg_channel!r}: {exc}")
        else:
            print("TG_CHANNEL ainda não definido. Rode `python -m app.dialogs --channels` para achar o ID.")
    except ApiIdInvalidError:
        raise SystemExit("O Telegram recusou TG_API_ID/TG_API_HASH. Confira os dois em https://my.telegram.org.") from None
    except PhoneNumberInvalidError:
        raise SystemExit("O Telegram recusou o telefone. Use o formato +5511999999999 (confira TG_PHONE no .env).") from None
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
