"""Aplica mensagens do canal no banco: índice, aulas, materiais. Sem dependência de rede."""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import IndexEntry, Lesson, Material, Module, Submodule, SyncState
from app.parser import (
    ModuleRef, is_index_message, merge_indexes, parse_caption, parse_index, resolve_lesson,
)
from app.parser.index import IndexModule

from .records import MessageRecord

log = logging.getLogger(__name__)

NO_HASHTAG_ORDER_BASE = 10_000_000  # aulas sem hashtag vão para o fim, na ordem das mensagens


@dataclass
class Unmatched:
    message_id: int
    hashtag: str | None
    problems: list[str]
    preview: str


@dataclass
class SyncReport:
    messages_seen: int = 0
    index_messages: int = 0
    lessons_created: int = 0
    lessons_updated: int = 0
    materials: int = 0
    ignored: int = 0
    last_message_id: int | None = None
    unmatched: list[Unmatched] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


# ------------------------------------------------------------------ estado
def get_state(s: Session, key: str, default: str | None = None) -> str | None:
    row = s.get(SyncState, key)
    return row.value if row else default


def set_state(s: Session, key: str, value: str) -> None:
    row = s.get(SyncState, key)
    if row:
        row.value = value
    else:
        s.add(SyncState(key=key, value=value))


# ------------------------------------------------------------------ helpers
def _upsert_module(s: Session, number: int, name: str | None, *, from_index: bool = False) -> Module:
    mod = s.get(Module, number)
    if mod is None:
        mod = Module(number=number, name=name or f"Módulo {number:03d}", in_index=from_index)
        s.add(mod)
        s.flush()
    elif from_index:
        mod.name, mod.in_index = name or mod.name, True
    elif not mod.in_index and name:
        mod.name = name
    return mod


def _upsert_submodule(s: Session, module_number: int, number: int, name: str | None) -> Submodule:
    sub = s.scalar(select(Submodule).where(Submodule.module_number == module_number, Submodule.number == number))
    if sub is None:
        sub = Submodule(module_number=module_number, number=number, name=name or f"Parte {number:03d}")
        s.add(sub)
        s.flush()
    elif name:
        sub.name = name
    return sub


def _index_lookup(s: Session) -> dict[str, ModuleRef]:
    rows = s.execute(select(IndexEntry.hashtag, Module.number, Module.name).join(Module))
    return {tag: ModuleRef(num, name) for tag, num, name in rows}


def _stored_index(s: Session) -> list[IndexModule]:
    mods: dict[int, IndexModule] = {}
    for tag, num, name in s.execute(select(IndexEntry.hashtag, Module.number, Module.name).join(Module)):
        mods.setdefault(num, IndexModule(num, name)).hashtags.append(tag)
    for m in s.scalars(select(Module).where(Module.in_index)):
        mods.setdefault(m.number, IndexModule(m.number, m.name))
    return list(mods.values())


def apply_index(s: Session, texts: list[str]) -> int:
    """Mescla mensagens de índice no índice salvo. Retorna quantos módulos tem o índice."""
    parsed = [parse_index(t) for t in texts]
    merged = merge_indexes(_stored_index(s), *parsed)
    for mod in merged:
        _upsert_module(s, mod.number, mod.name, from_index=True)
        for tag in mod.hashtags:
            entry = s.get(IndexEntry, tag)
            if entry is None:
                s.add(IndexEntry(hashtag=tag, module_number=mod.number))
            else:
                entry.module_number = mod.number
    s.flush()
    return len(merged)


def _apply_video(s: Session, rec: MessageRecord, lookup: dict[str, ModuleRef], report: SyncReport) -> None:
    draft = resolve_lesson(rec.text, lookup, file_name=rec.file_name)
    key = draft.hashtag or f"MSG{rec.id}"
    order = draft.order if draft.order is not None else NO_HASHTAG_ORDER_BASE + rec.id

    module_number = sub_id = None
    if draft.module:
        module_number = _upsert_module(s, draft.module.number, draft.module.name).number
        if draft.submodule_number is not None:
            sub_id = _upsert_submodule(s, module_number, draft.submodule_number, draft.submodule_name).id

    lesson = s.scalar(select(Lesson).where(Lesson.key == key))
    if lesson is not None and lesson.message_id > rec.id:
        log.info("Ignorando msg %s: %s já existe numa mensagem mais nova (%s)", rec.id, key, lesson.message_id)
        report.ignored += 1
        return
    if lesson is None:
        lesson = Lesson(key=key)
        s.add(lesson)
        report.lessons_created += 1
    else:
        report.lessons_updated += 1

    lesson.hashtag = draft.hashtag
    lesson.order = order
    lesson.module_number = module_number
    lesson.submodule_id = sub_id
    lesson.number = draft.lesson_number
    lesson.title = draft.title
    lesson.message_id = rec.id
    lesson.duration = rec.duration
    lesson.size = rec.size
    lesson.mime_type = rec.mime_type
    lesson.file_name = rec.file_name
    lesson.has_thumb = rec.has_thumb
    lesson.caption = rec.text
    lesson.matched = draft.matched

    if not draft.matched:
        preview = " | ".join(line.strip() for line in rec.text.splitlines() if line.strip())[:120]
        report.unmatched.append(Unmatched(rec.id, draft.hashtag, draft.problems, preview or rec.file_name or ""))
        log.warning("Legenda fora do padrão (msg %s, %s): %s", rec.id, key, "; ".join(draft.problems))


def _apply_document(s: Session, rec: MessageRecord, lookup: dict[str, ModuleRef], report: SyncReport) -> None:
    pc = parse_caption(rec.text)
    lesson = s.scalar(select(Lesson).where(Lesson.hashtag == pc.hashtag)) if pc.hashtag else None
    module_number = None
    if lesson is not None:
        module_number = lesson.module_number
    elif pc.module_number is not None:
        module_number = _upsert_module(s, pc.module_number, pc.module_name).number
    elif pc.hashtag and pc.hashtag in lookup:
        module_number = lookup[pc.hashtag].number

    if lesson is None and module_number is None and pc.hashtag is None:
        log.debug("Documento %s ignorado (não deu para associar)", rec.id)
        report.ignored += 1
        return

    mat = s.scalar(select(Material).where(Material.message_id == rec.id)) or Material(message_id=rec.id)
    s.add(mat)
    mat.lesson_id = lesson.id if lesson else None
    mat.module_number = module_number
    mat.hashtag = pc.hashtag
    mat.file_name = rec.file_name
    mat.size = rec.size
    mat.mime_type = rec.mime_type
    mat.caption = rec.text
    report.materials += 1


def _fixup(s: Session, lookup: dict[str, ModuleRef]) -> None:
    """Aulas/materiais sem módulo cujo hashtag agora aparece no índice; materiais sem aula."""
    for lesson in s.scalars(select(Lesson).where(Lesson.module_number.is_(None), Lesson.hashtag.is_not(None))):
        if ref := lookup.get(lesson.hashtag):
            lesson.module_number = ref.number
    for mat in s.scalars(select(Material).where(Material.lesson_id.is_(None), Material.hashtag.is_not(None))):
        if lesson := s.scalar(select(Lesson).where(Lesson.hashtag == mat.hashtag)):
            mat.lesson_id, mat.module_number = lesson.id, lesson.module_number
        elif mat.module_number is None and (ref := lookup.get(mat.hashtag)):
            mat.module_number = ref.number


def apply_records(s: Session, records: list[MessageRecord]) -> SyncReport:
    """Processa um lote de mensagens: primeiro índices, depois vídeos, depois documentos."""
    report = SyncReport(messages_seen=len(records))
    records = sorted(records, key=lambda r: r.id)

    index_texts = [r.text for r in records if r.kind == "text" and is_index_message(r.text)]
    report.index_messages = len(index_texts)
    if index_texts:
        apply_index(s, index_texts)
    lookup = _index_lookup(s)

    for rec in records:
        if rec.kind == "video":
            _apply_video(s, rec, lookup, report)
    s.flush()
    for rec in records:
        if rec.kind == "document":
            _apply_document(s, rec, lookup, report)
    _fixup(s, lookup)

    if records:
        report.last_message_id = records[-1].id
        prev = int(get_state(s, "last_message_id", "0") or 0)
        set_state(s, "last_message_id", str(max(prev, records[-1].id)))
    s.flush()
    return report


# ------------------------------------------------------------------ resumo
def summarize(s: Session) -> dict:
    """Resumo do que está indexado: módulos (na ordem), aulas por módulo, lacunas."""
    modules = [
        {"number": m.number, "name": m.name, "in_index": m.in_index, "lessons": len(m.lessons)}
        for m in s.scalars(select(Module).order_by(Module.number))
    ]
    no_module = len(s.scalars(select(Lesson.id).where(Lesson.module_number.is_(None))).all())
    indexed = set(s.scalars(select(IndexEntry.hashtag)))
    present = {t for t in s.scalars(select(Lesson.hashtag)) if t}
    return {
        "modules": modules,
        "lessons_total": sum(m["lessons"] for m in modules) + no_module,
        "lessons_without_module": no_module,
        "missing_from_channel": sorted(indexed - present),
    }
