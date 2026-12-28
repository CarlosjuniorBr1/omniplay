"""Downloads para uso offline: fila com um download por vez, retomável (arquivo .part)."""
from __future__ import annotations

import asyncio
import logging
import shutil
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.db.models import Lesson
from app.services.storage import video_cache_path

log = logging.getLogger(__name__)

State = Literal["queued", "downloading", "done", "error"]


@dataclass(eq=False)
class Job:
    lesson_id: int
    message_id: int
    title: str
    path: Path
    total: int
    done_bytes: int = 0
    state: State = "queued"
    error: str | None = None
    canceled: bool = False

    @property
    def part(self) -> Path:
        return self.path.with_name(self.path.name + ".part")

    def to_dict(self) -> dict:
        return {
            "lesson_id": self.lesson_id, "title": self.title, "state": self.state, "total": self.total,
            "done_bytes": self.done_bytes, "error": self.error,
            "percent": int(self.done_bytes * 100 / self.total) if self.total else 0,
        }


class DownloadManager:
    def __init__(self, streamer, videos_dir: Path, limit_bytes: int) -> None:  # noqa: ANN001
        self.streamer = streamer
        self.videos_dir = videos_dir
        self.limit_bytes = limit_bytes  # 0 = sem limite
        self.jobs: dict[int, Job] = {}
        self._queue: deque[Job] = deque()
        self._worker: asyncio.Task | None = None

    def path_for(self, lesson: Lesson) -> Path:
        return video_cache_path(self.videos_dir, lesson.message_id, lesson.mime_type, lesson.file_name)

    def used_bytes(self) -> int:
        return sum(p.stat().st_size for p in self.videos_dir.iterdir() if p.is_file())

    def status(self) -> dict:
        return {"items": [j.to_dict() for j in self.jobs.values()],
                "used_bytes": self.used_bytes(), "limit_bytes": self.limit_bytes}

    def enqueue(self, lesson: Lesson) -> bool:
        """Coloca na fila. False se já está no disco ou na fila."""
        path = self.path_for(lesson)
        current = self.jobs.get(lesson.id)
        if path.exists() or (current and current.state in ("queued", "downloading")):
            return False
        job = Job(lesson.id, lesson.message_id, lesson.title, path, lesson.size or 0)
        self.jobs[lesson.id] = job
        self._queue.append(job)
        if self._worker is None or self._worker.done():
            self._worker = asyncio.create_task(self._run())
        return True

    def remove(self, lesson: Lesson) -> None:
        """Cancela o download em andamento/na fila e apaga o arquivo local."""
        job = self.jobs.pop(lesson.id, None)
        if job:
            job.canceled = True
        path = self.path_for(lesson)
        path.unlink(missing_ok=True)
        if job is None or job.state != "downloading":  # em andamento: quem apaga o .part é o worker
            path.with_name(path.name + ".part").unlink(missing_ok=True)

    async def stop(self) -> None:
        if self._worker and not self._worker.done():
            self._worker.cancel()
            await asyncio.gather(self._worker, return_exceptions=True)

    # ------------------------------------------------------------------
    async def _run(self) -> None:
        while self._queue:
            job = self._queue.popleft()
            if job.canceled:
                continue
            try:
                await self._download(job)
            except Exception as exc:  # noqa: BLE001 - fica registrado no job
                log.warning("Download da aula %s falhou: %s", job.lesson_id, exc)
                job.state, job.error = "error", str(exc) or type(exc).__name__

    def _check_space(self, job: Job, have: int) -> None:
        need = job.total - have
        if self.limit_bytes and self.used_bytes() + need > self.limit_bytes:
            raise RuntimeError("Limite de espaço offline atingido (VIDEO_CACHE_LIMIT_GB). Remova algum vídeo baixado.")
        if shutil.disk_usage(self.videos_dir).free < need:
            raise RuntimeError("Espaço em disco insuficiente.")

    async def _download(self, job: Job) -> None:
        job.state = "downloading"
        if not job.total:
            job.total = await self.streamer.file_size(job.message_id)
        have = job.part.stat().st_size if job.part.exists() else 0
        if have > job.total:
            job.part.unlink()
            have = 0
        self._check_space(job, have)
        job.done_bytes = have
        log.info("Baixando aula %s (%s)%s", job.lesson_id, job.title, f" a partir de {have} bytes" if have else "")
        if have < job.total:
            with job.part.open("ab") as f:
                async for chunk in self.streamer.iter_range(job.message_id, have, job.total - 1):
                    if job.canceled:
                        break
                    await asyncio.to_thread(f.write, chunk)
                    job.done_bytes += len(chunk)
        if job.canceled:
            job.part.unlink(missing_ok=True)
            return
        if job.done_bytes != job.total:
            raise RuntimeError("O Telegram encerrou a transferência antes do fim. Tente de novo para continuar.")
        job.part.replace(job.path)
        job.state = "done"
