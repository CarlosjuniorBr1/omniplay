"""Catálogo para a interface: módulos, submódulos, aulas, progresso, navegação e busca."""
from __future__ import annotations

import unicodedata
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.db.models import Lesson, Material, Module, Progress, utcnow
from app.services.storage import video_cache_path

COMPLETE_RATIO = 0.9
NO_MODULE = -1  # número usado na API para as aulas sem módulo
NO_MODULE_NAME = "Outras aulas"


def offline_files(videos_dir: Path) -> set[str]:
    return {p.name for p in videos_dir.iterdir() if p.suffix != ".part"} if videos_dir.is_dir() else set()


def lesson_card(lesson: Lesson, offline: set[str]) -> dict:
    p = lesson.progress
    duration = lesson.duration or (p.duration if p else None)
    percent = 0
    if p:
        percent = 100 if p.completed else round(min(1, p.position_seconds / duration) * 100) if duration else 0
    file = video_cache_path(Path(), lesson.message_id, lesson.mime_type, lesson.file_name).name
    return {
        "id": lesson.id,
        "hashtag": lesson.hashtag,
        "number": lesson.number,
        "title": lesson.title,
        "duration": duration,
        "size": lesson.size,
        "module_number": NO_MODULE if lesson.module_number is None else lesson.module_number,
        "module_name": lesson.module.name if lesson.module else NO_MODULE_NAME,
        "submodule_name": lesson.submodule.name if lesson.submodule else None,
        "position_seconds": p.position_seconds if p else 0,
        "completed": bool(p and p.completed),
        "percent": percent,
        "offline": file in offline,
    }


def material_card(m: Material) -> dict:
    return {"id": m.id, "file_name": m.file_name or f"material-{m.message_id}", "size": m.size,
            "mime_type": m.mime_type}


def _all_lessons(s: Session) -> list[Lesson]:
    return list(s.scalars(
        select(Lesson).order_by(Lesson.order, Lesson.id).options(
            joinedload(Lesson.module), joinedload(Lesson.submodule), joinedload(Lesson.progress))
    ))


def _grouped(lessons: list[Lesson]) -> list[tuple[int, list[tuple[int | None, list[Lesson]]]]]:
    """Agrupa em módulo -> submódulo. Submódulos seguem a primeira aula (ordem das hashtags)."""
    modules: dict[int, dict[int | None, list[Lesson]]] = {}
    for le in lessons:
        num = NO_MODULE if le.module_number is None else le.module_number
        modules.setdefault(num, {}).setdefault(le.submodule_id, []).append(le)
    ordered = sorted(modules, key=lambda n: (n == NO_MODULE, n))
    return [(n, list(modules[n].items())) for n in ordered]


def course_order(s: Session) -> list[Lesson]:
    """Todas as aulas na mesma sequência em que a interface as mostra."""
    return [le for _, subs in _grouped(_all_lessons(s)) for _, items in subs for le in items]


def list_modules(s: Session, offline: set[str]) -> list[dict]:
    groups = dict(_grouped(_all_lessons(s)))
    modules = {m.number: m for m in s.scalars(select(Module).order_by(Module.number))}
    materials: dict[int, list[dict]] = {}
    for mat in s.scalars(select(Material).order_by(Material.message_id)):
        if mat.module_number is not None:
            materials.setdefault(mat.module_number, []).append(material_card(mat))

    numbers = list(modules) + ([NO_MODULE] if NO_MODULE in groups else [])
    out = []
    for n in numbers:
        subs = [
            {"id": sid, "number": items[0].submodule.number if sid is not None else None,
             "name": items[0].submodule.name if sid is not None else None,
             "lessons": [lesson_card(le, offline) for le in items]}
            for sid, items in groups.get(n, [])
        ]
        cards = [c for sub in subs for c in sub["lessons"]]
        done = sum(c["completed"] for c in cards)
        out.append({
            "number": n,
            "name": modules[n].name if n in modules else NO_MODULE_NAME,
            "lessons_total": len(cards),
            "lessons_completed": done,
            "percent": int(done * 100 / len(cards)) if cards else 0,
            "duration": sum(c["duration"] or 0 for c in cards),
            "submodules": subs,
            "materials": materials.get(n, []),
        })
    return out


def lessons_of_module(s: Session, number: int) -> list[Lesson]:
    return [le for le in course_order(s) if (NO_MODULE if le.module_number is None else le.module_number) == number]


def continue_watching(s: Session, offline: set[str], limit: int = 20) -> list[dict]:
    rows = s.scalars(
        select(Lesson).join(Progress)
        .where(Progress.completed.is_(False), Progress.position_seconds > 0)
        .order_by(Progress.updated_at.desc()).limit(limit)
    )
    return [lesson_card(le, offline) for le in rows]


def lesson_detail(s: Session, lesson_id: int, offline: set[str]) -> dict | None:
    lesson = s.get(Lesson, lesson_id, options=[selectinload(Lesson.materials)])
    if lesson is None:
        return None
    seq = course_order(s)
    i = next(i for i, le in enumerate(seq) if le.id == lesson_id)
    siblings = [le for le in seq
                if le.module_number == lesson.module_number and le.submodule_id == lesson.submodule_id]
    return {
        **lesson_card(lesson, offline),
        "previous": lesson_card(seq[i - 1], offline) if i > 0 else None,
        "next": lesson_card(seq[i + 1], offline) if i + 1 < len(seq) else None,
        "siblings": [lesson_card(le, offline) for le in siblings],
        "materials": [material_card(m) for m in lesson.materials],
    }


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


def search(s: Session, q: str, offline: set[str], limit: int = 60) -> list[dict]:
    """Busca por título (ou hashtag), ignorando acentos e maiúsculas; todos os termos precisam aparecer."""
    terms = _fold(q).split()
    if not terms:
        return []
    hits = []
    for le in course_order(s):
        hay = _fold(f"{le.title} #{le.hashtag or ''}")
        if all(t in hay for t in terms):
            hits.append(lesson_card(le, offline))
            if len(hits) >= limit:
                break
    return hits


# ------------------------------------------------------------------ progresso
def _progress(s: Session, lesson_id: int) -> Progress:
    p = s.get(Progress, lesson_id)
    if p is None:
        p = Progress(lesson_id=lesson_id, position_seconds=0, completed=False)
        s.add(p)
    p.updated_at = utcnow()
    return p


def save_progress(s: Session, lesson: Lesson, position: float, duration: float | None) -> Progress:
    p = _progress(s, lesson.id)
    total = duration or lesson.duration
    p.position_seconds = min(position, total) if total else position
    p.duration = total
    # Rever uma aula concluída não a "desconclui"; para isso existe set_completed.
    if total and p.position_seconds / total >= COMPLETE_RATIO:
        p.completed = True
    return p


def set_completed(s: Session, lesson: Lesson, completed: bool) -> Progress:
    p = _progress(s, lesson.id)
    p.completed = completed
    if not completed:
        p.position_seconds = 0
    return p
