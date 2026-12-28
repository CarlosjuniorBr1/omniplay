"""Sobe o servidor HTTP, sempre em loopback.

Uso (dentro de backend/):  python -m app.serve [--reload]
"""
from __future__ import annotations

import argparse

import uvicorn

from app.config import get_settings


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--reload", action="store_true")
    args = p.parse_args()
    s = get_settings()  # valida API_HOST (só loopback)
    uvicorn.run("app.main:app", host=s.api_host, port=s.api_port, reload=args.reload, log_level=s.log_level.lower())


if __name__ == "__main__":
    main()
