"""Thumbnails: cache em disco + placeholder SVG."""
from __future__ import annotations

import hashlib
import html
import logging
from pathlib import Path

log = logging.getLogger(__name__)


def thumb_path(thumbs_dir: Path, message_id: int) -> Path:
    return thumbs_dir / f"{message_id}.jpg"


async def download_thumb(client, message, dest: Path) -> Path | None:  # noqa: ANN001
    """Baixa a maior thumbnail da mensagem para `dest` (escrita atômica)."""
    tmp = dest.with_suffix(".part")
    try:
        result = await client.download_media(message, file=str(tmp), thumb=-1)
    except Exception as exc:  # noqa: BLE001
        log.warning("Falha ao baixar thumb da msg %s: %s", message.id, exc)
        tmp.unlink(missing_ok=True)
        return None
    if not result:
        tmp.unlink(missing_ok=True)
        return None
    produced = Path(result)
    produced.replace(dest)
    return dest


_PALETTE = ["#7f1d1d", "#1e3a8a", "#14532d", "#581c87", "#7c2d12", "#134e4a", "#3f3f46", "#831843"]


def placeholder_svg(module_name: str, title: str) -> str:
    """Card 16:9 com o nome do módulo e o título; cor estável por módulo."""
    idx = int(hashlib.md5(module_name.encode()).hexdigest(), 16) % len(_PALETTE)
    color = _PALETTE[idx]

    def wrap(text: str, width: int, max_lines: int) -> list[str]:
        words, lines, cur = text.split(), [], ""
        for w in words:
            if len(cur) + len(w) + 1 > width and cur:
                lines.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}".strip()
        if cur:
            lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1][: width - 1] + "…"
        return lines

    mod = html.escape(module_name[:48])
    title_lines = "".join(
        f'<tspan x="32" dy="{0 if i == 0 else 40}">{html.escape(line)}</tspan>'
        for i, line in enumerate(wrap(title, 30, 3))
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360" viewBox="0 0 640 360">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="{color}"/><stop offset="1" stop-color="#0a0a0a"/></linearGradient></defs>
<rect width="640" height="360" fill="url(#g)"/>
<text x="32" y="52" fill="#e5e5e5" font-family="Segoe UI, Arial, sans-serif" font-size="20" opacity="0.8">{mod}</text>
<text x="32" y="200" fill="#ffffff" font-family="Segoe UI, Arial, sans-serif" font-size="32" font-weight="700">{title_lines}</text>
</svg>"""
