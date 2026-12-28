"""Aplicação FastAPI. Uma única conexão Telethon é aberta no lifespan."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import catalog as catalog_api
from app.api import downloads as downloads_api
from app.api import lessons as lessons_api
from app.api import stream as stream_api
from app.api import sync as sync_api
from app.api import telegram as telegram_api
from app.api import web
from app.config import get_settings
from app.db import init_db
from app.logging_setup import setup_logging
from app.services.downloads import DownloadManager
from app.services.streaming import TelegramStreamer
from app.services.sync import SyncService
from app.telegram.client import TelegramManager

log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    setup_logging(settings.log_level)
    settings.ensure_dirs()
    init_db(settings.db_path)
    tg = TelegramManager(settings)
    app.state.settings = settings
    app.state.tg = tg
    app.state.sync = SyncService(tg, settings)
    app.state.streamer = TelegramStreamer(tg)
    app.state.downloads = DownloadManager(app.state.streamer, settings.videos_path, settings.video_cache_limit_bytes)
    await tg.start()
    try:
        yield
    finally:
        await app.state.downloads.stop()
        await tg.stop()


app = FastAPI(title="Telegram Course Player", version="0.1.0", lifespan=lifespan)

# Dev server do Angular (ng serve) em localhost:4200
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200", "http://127.0.0.1:4200"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Range", "Accept-Ranges", "Content-Length"],
)

app.include_router(telegram_api.router)
app.include_router(sync_api.router)
app.include_router(lessons_api.router)
app.include_router(stream_api.router)
app.include_router(catalog_api.router)
app.include_router(downloads_api.router)


@app.get("/api/health", tags=["meta"])
async def health() -> dict:
    return {"status": "ok"}


# Por último: captura tudo que não é /api e entrega o Angular.
app.include_router(web.router)
