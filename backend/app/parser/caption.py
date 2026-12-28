"""Legenda de vídeo:

    #F0065 aula

    004 - Encontros Ao Vivo
    =001 - Clique para assistir
    ==014 - Carreira na Microsoft ... - Indexado por @DevWorldHub
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .hashtags import extract_hashtags

_SEP = r"\s*[-–—]\s*"
_LESSON_RE = re.compile(rf"^\s*==\s*(\d{{1,4}}){_SEP}(.+?)\s*$")
_SUB_RE = re.compile(rf"^\s*=\s*(\d{{1,4}}){_SEP}(.+?)\s*$")
_MODULE_RE = re.compile(rf"^\s*(\d{{1,4}}){_SEP}(.+?)\s*$")

# "- Indexado por @canal", "| Postado por @x", "via @x" no fim do título
_SUFFIX_RE = re.compile(
    r"\s*(?:[-–—|•]\s*)?(?:indexad[oa]|postad[oa]|enviad[oa]|upload(?:ed)?|via)\s*(?:por|by)?\s*@\w+.*$",
    re.IGNORECASE,
)
_TRAILING_MENTION_RE = re.compile(r"\s*[-–—|•]\s*@\w+\s*$")
_HASHTAG_LINE_RE = re.compile(r"^\s*(?:#\w+\s*)+(?:\w+)?\s*$")


def clean_title(title: str) -> str:
    t = _SUFFIX_RE.sub("", title or "")
    t = _TRAILING_MENTION_RE.sub("", t)
    return re.sub(r"\s{2,}", " ", t).strip(" -–—|•\t")


@dataclass
class ParsedCaption:
    hashtag: str | None = None
    module_number: int | None = None
    module_name: str | None = None
    submodule_number: int | None = None
    submodule_name: str | None = None
    lesson_number: int | None = None
    title: str | None = None
    other_lines: list[str] = field(default_factory=list)

    @property
    def matched(self) -> bool:
        """Legenda no padrão completo (hashtag + módulo + título)."""
        return bool(self.hashtag and self.module_number is not None and self.title)


def parse_caption(text: str | None) -> ParsedCaption:
    pc = ParsedCaption()
    tags = extract_hashtags(text or "")
    pc.hashtag = tags[0] if tags else None

    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if m := _LESSON_RE.match(line):
            if pc.title is None:
                pc.lesson_number, pc.title = int(m.group(1)), clean_title(m.group(2)) or None
        elif m := _SUB_RE.match(line):
            if pc.submodule_number is None:
                pc.submodule_number, pc.submodule_name = int(m.group(1)), clean_title(m.group(2))
        elif m := _MODULE_RE.match(line):
            if pc.module_number is None:
                pc.module_number, pc.module_name = int(m.group(1)), clean_title(m.group(2))
        elif _HASHTAG_LINE_RE.match(line):
            continue  # "#F0065 aula"
        else:
            cleaned = clean_title(line)
            if cleaned:
                pc.other_lines.append(cleaned)
    return pc
