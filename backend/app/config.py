"""Configuração carregada do arquivo .env na raiz do repositório."""
from __future__ import annotations

import ipaddress
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> raiz do repositório
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    tg_api_id: int = Field(default=0)
    tg_api_hash: str = Field(default="")
    tg_phone: str | None = None
    tg_channel: str | None = None
    tg_session: str = "data/course_player"

    data_dir: str = "data"
    video_cache_limit_gb: float = Field(default=50, ge=0)  # 0 = sem limite

    api_host: str = "127.0.0.1"
    api_port: int = 8000

    log_level: str = "INFO"

    @field_validator("tg_phone", "tg_channel", mode="before")
    @classmethod
    def _empty_to_none(cls, v: object) -> object:
        if isinstance(v, str) and not v.strip():
            return None
        return v.strip() if isinstance(v, str) else v

    @field_validator("api_host")
    @classmethod
    def _loopback_only(cls, v: str) -> str:
        host = v.strip()
        if host == "localhost":
            return "127.0.0.1"
        try:
            if ipaddress.ip_address(host).is_loopback:
                return host
        except ValueError:
            pass
        raise ValueError(
            f"API_HOST={host!r} não é permitido: o servidor só pode escutar em loopback (127.0.0.1)."
        )

    # ---- caminhos derivados -------------------------------------------------
    def _resolve(self, p: str) -> Path:
        path = Path(p)
        return path if path.is_absolute() else REPO_ROOT / path

    @property
    def video_cache_limit_bytes(self) -> int:
        return int(self.video_cache_limit_gb * 1024**3)

    @property
    def data_path(self) -> Path:
        return self._resolve(self.data_dir)

    @property
    def session_path(self) -> Path:
        """Caminho da sessão SEM a extensão .session (Telethon adiciona sozinho)."""
        return self._resolve(self.tg_session)

    @property
    def thumbs_path(self) -> Path:
        return self.data_path / "thumbs"

    @property
    def videos_path(self) -> Path:
        return self.data_path / "videos"

    @property
    def db_path(self) -> Path:
        return self.data_path / "course.db"

    def ensure_dirs(self) -> None:
        for d in (self.data_path, self.thumbs_path, self.videos_path, self.session_path.parent):
            d.mkdir(parents=True, exist_ok=True)

    def require_telegram_credentials(self) -> None:
        if not self.tg_api_id or not self.tg_api_hash:
            raise SystemExit(
                "TG_API_ID e TG_API_HASH não configurados.\n"
                f"Copie .env.example para {REPO_ROOT / '.env'} e preencha com os dados de "
                "https://my.telegram.org (API development tools)."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
