"""Configuração de logs no console."""
from __future__ import annotations

import logging

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(level=level.upper(), format=_FORMAT, datefmt="%H:%M:%S", force=True)
    # Telethon é bem verboso em INFO; só mostra avisos dele.
    logging.getLogger("telethon").setLevel(logging.WARNING)
