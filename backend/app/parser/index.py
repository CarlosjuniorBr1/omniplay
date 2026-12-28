"""Mensagem de índice: '= NNN - Nome do módulo' seguido das hashtags das aulas.

Exemplo:
    = 002 - Bônus MBA
    #F0002 #F0003 #F0004 ... #F0047

Um '...' entre duas hashtags é interpretado como intervalo (F0004..F0047).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .hashtags import HASHTAG_RE, hashtag_number, normalize_hashtag

_HEADER_RE = re.compile(r"^\s*=\s*(\d{1,4})\s*[-–—]\s*(.+?)\s*$")
_RANGE_RE = re.compile(r"#F(\d{1,6})\s*(?:\.{2,}|…)\s*#F(\d{1,6})", re.IGNORECASE)
_MAX_RANGE = 2000  # proteção contra intervalos absurdos


@dataclass
class IndexModule:
    number: int
    name: str
    hashtags: list[str] = field(default_factory=list)


def _hashtags_in_line(line: str) -> list[str]:
    tags: list[str] = []
    pos = 0
    for rm in _RANGE_RE.finditer(line):
        tags += [normalize_hashtag(m.group(0)) for m in HASHTAG_RE.finditer(line, pos, rm.start())]
        a, b = int(rm.group(1)), int(rm.group(2))
        if a <= b and b - a <= _MAX_RANGE:
            tags += [f"F{n:04d}" for n in range(a, b + 1)]
        else:
            tags += [normalize_hashtag("F" + rm.group(1)), normalize_hashtag("F" + rm.group(2))]
        pos = rm.end()
    tags += [normalize_hashtag(m.group(0)) for m in HASHTAG_RE.finditer(line, pos)]
    return tags


def parse_index(text: str) -> list[IndexModule]:
    modules: list[IndexModule] = []
    current: IndexModule | None = None
    for raw in (text or "").splitlines():
        if (h := _HEADER_RE.match(raw)) and not raw.lstrip().startswith("=="):
            current = IndexModule(number=int(h.group(1)), name=h.group(2))
            modules.append(current)
            continue
        if current is not None:
            for tag in _hashtags_in_line(raw):
                if tag not in current.hashtags:
                    current.hashtags.append(tag)
    return modules


def is_index_message(text: str) -> bool:
    """Heurística: pelo menos um cabeçalho '= NNN - ...' com hashtags embaixo e >= 2 hashtags no total.

    Uma legenda de vídeo tem só uma hashtag, então não é confundida com o índice.
    """
    mods = parse_index(text)
    return any(m.hashtags for m in mods) and sum(len(m.hashtags) for m in mods) >= 2


def merge_indexes(*indexes: list[IndexModule]) -> list[IndexModule]:
    """Junta vários índices (ex.: índice dividido em várias mensagens). O último vence em conflitos."""
    by_num: dict[int, IndexModule] = {}
    owner: dict[str, int] = {}
    for idx in indexes:
        for mod in idx:
            target = by_num.setdefault(mod.number, IndexModule(mod.number, mod.name))
            target.name = mod.name
            for tag in mod.hashtags:
                prev = owner.get(tag)
                if prev is not None and prev != mod.number:
                    by_num[prev].hashtags.remove(tag)
                if tag not in target.hashtags:
                    target.hashtags.append(tag)
                owner[tag] = mod.number
    for m in by_num.values():
        m.hashtags.sort(key=hashtag_number)
    return sorted(by_num.values(), key=lambda m: m.number)
