"""Hashtags de aula no formato #F0001."""
from __future__ import annotations

import re

HASHTAG_RE = re.compile(r"#F(\d{1,6})\b", re.IGNORECASE)
_WIDTH = 4


def normalize_hashtag(raw: str) -> str:
    """'#f65' / 'F0065' / '#F0065' -> 'F0065'."""
    m = re.fullmatch(r"#?F(\d{1,6})", raw.strip(), re.IGNORECASE)
    if not m:
        raise ValueError(f"hashtag inválida: {raw!r}")
    return f"F{int(m.group(1)):0{_WIDTH}d}"


def hashtag_number(tag: str) -> int:
    return int(normalize_hashtag(tag)[1:])


def extract_hashtags(text: str) -> list[str]:
    """Hashtags na ordem em que aparecem, sem duplicatas."""
    seen: dict[str, None] = {}
    for m in HASHTAG_RE.finditer(text or ""):
        seen.setdefault(f"F{int(m.group(1)):0{_WIDTH}d}", None)
    return list(seen)
