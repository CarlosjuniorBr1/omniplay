"""Caminhos dos vídeos baixados para uso offline."""
from __future__ import annotations

import mimetypes
import re
from pathlib import Path


def video_extension(mime: str | None, file_name: str | None) -> str:
    # O nome vem do Telegram: só aceita extensão simples, para nunca virar parte de um caminho.
    if file_name and (m := re.search(r"\.([A-Za-z0-9]{1,5})$", file_name)) and m[1].lower() != "part":
        return "." + m[1].lower()
    return mimetypes.guess_extension(mime or "") or ".mp4"


def video_cache_path(videos_dir: Path, message_id: int, mime: str | None, file_name: str | None) -> Path:
    """Arquivo completo em cache (downloads em andamento usam o sufixo .part)."""
    return videos_dir / f"{message_id}{video_extension(mime, file_name)}"
