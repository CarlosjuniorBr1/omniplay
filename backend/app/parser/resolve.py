"""Combina legenda + índice numa aula, de forma tolerante."""
from __future__ import annotations

from dataclasses import dataclass

from .caption import ParsedCaption, parse_caption
from .hashtags import hashtag_number
from .index import IndexModule


@dataclass
class ModuleRef:
    number: int
    name: str


@dataclass
class LessonDraft:
    hashtag: str | None
    order: int | None              # número da hashtag = ordem global do curso
    module: ModuleRef | None
    submodule_number: int | None
    submodule_name: str | None
    lesson_number: int | None
    title: str
    matched: bool                  # legenda no padrão completo
    problems: list[str]


def build_index_lookup(index: list[IndexModule]) -> dict[str, ModuleRef]:
    return {tag: ModuleRef(m.number, m.name) for m in index for tag in m.hashtags}


def resolve_lesson(
    caption: str | ParsedCaption | None,
    index_lookup: dict[str, ModuleRef],
    file_name: str | None = None,
) -> LessonDraft:
    pc = caption if isinstance(caption, ParsedCaption) else parse_caption(caption)
    problems: list[str] = []

    if pc.hashtag is None:
        problems.append("sem hashtag #Fxxxx")

    indexed = index_lookup.get(pc.hashtag) if pc.hashtag else None
    module: ModuleRef | None = None
    if pc.module_number is not None:
        # Nome do índice tem prioridade (é a fonte "oficial"); senão o da legenda.
        name = indexed.name if indexed and indexed.number == pc.module_number else pc.module_name
        module = ModuleRef(pc.module_number, name or f"Módulo {pc.module_number:03d}")
        if indexed and indexed.number != pc.module_number:
            problems.append(f"legenda diz módulo {pc.module_number}, índice diz {indexed.number}")
    elif indexed:
        module = indexed
        problems.append("módulo obtido pelo índice")
    else:
        problems.append("módulo desconhecido")

    title = pc.title
    if not title:
        if pc.other_lines:
            title = pc.other_lines[0]
        elif file_name:
            title = file_name.rsplit(".", 1)[0]
        else:
            title = f"Aula #{pc.hashtag}" if pc.hashtag else "Aula sem título"
        problems.append("título fora do padrão")

    return LessonDraft(
        hashtag=pc.hashtag,
        order=hashtag_number(pc.hashtag) if pc.hashtag else None,
        module=module,
        submodule_number=pc.submodule_number,
        submodule_name=pc.submodule_name,
        lesson_number=pc.lesson_number,
        title=title,
        matched=pc.matched,
        problems=problems,
    )
