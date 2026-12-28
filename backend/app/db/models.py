"""Modelos SQLite (SQLAlchemy 2.0)."""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Module(Base):
    __tablename__ = "modules"

    number: Mapped[int] = mapped_column(Integer, primary_key=True)  # "004" -> 4
    name: Mapped[str] = mapped_column(String(300))
    in_index: Mapped[bool] = mapped_column(Boolean, default=False)

    submodules: Mapped[list[Submodule]] = relationship(back_populates="module", order_by="Submodule.number")
    lessons: Mapped[list[Lesson]] = relationship(back_populates="module", order_by="Lesson.order")


class Submodule(Base):
    __tablename__ = "submodules"
    __table_args__ = (UniqueConstraint("module_number", "number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    module_number: Mapped[int] = mapped_column(ForeignKey("modules.number"))
    number: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(300))

    module: Mapped[Module] = relationship(back_populates="submodules")
    lessons: Mapped[list[Lesson]] = relationship(back_populates="submodule")


class IndexEntry(Base):
    """Hashtag -> módulo, conforme a mensagem de índice."""
    __tablename__ = "index_entries"

    hashtag: Mapped[str] = mapped_column(String(16), primary_key=True)
    module_number: Mapped[int] = mapped_column(ForeignKey("modules.number"))


class Lesson(Base):
    __tablename__ = "lessons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(32), unique=True)  # hashtag (F0065) ou MSG<id> se não tiver
    hashtag: Mapped[str | None] = mapped_column(String(16), index=True)
    order: Mapped[int] = mapped_column(Integer, index=True)    # número da hashtag = ordem do curso
    module_number: Mapped[int | None] = mapped_column(ForeignKey("modules.number"), index=True)
    submodule_id: Mapped[int | None] = mapped_column(ForeignKey("submodules.id"))
    number: Mapped[int | None] = mapped_column(Integer)         # "==014" -> 14
    title: Mapped[str] = mapped_column(String(500))

    message_id: Mapped[int] = mapped_column(Integer, index=True)
    duration: Mapped[float | None] = mapped_column(Float)
    size: Mapped[int | None] = mapped_column(Integer)
    mime_type: Mapped[str | None] = mapped_column(String(100))
    file_name: Mapped[str | None] = mapped_column(String(300))
    has_thumb: Mapped[bool] = mapped_column(Boolean, default=False)
    caption: Mapped[str | None] = mapped_column(Text)
    matched: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    module: Mapped[Module | None] = relationship(back_populates="lessons")
    submodule: Mapped[Submodule | None] = relationship(back_populates="lessons")
    progress: Mapped[Progress | None] = relationship(back_populates="lesson", uselist=False)
    materials: Mapped[list[Material]] = relationship(back_populates="lesson")


class Material(Base):
    """Documentos (PDF, zip, ...) associados a uma aula ou módulo."""
    __tablename__ = "materials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[int] = mapped_column(Integer, unique=True)
    lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id"))
    module_number: Mapped[int | None] = mapped_column(ForeignKey("modules.number"))
    hashtag: Mapped[str | None] = mapped_column(String(16))
    file_name: Mapped[str | None] = mapped_column(String(300))
    size: Mapped[int | None] = mapped_column(Integer)
    mime_type: Mapped[str | None] = mapped_column(String(100))
    caption: Mapped[str | None] = mapped_column(Text)

    lesson: Mapped[Lesson | None] = relationship(back_populates="materials")


class Progress(Base):
    __tablename__ = "progress"

    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"), primary_key=True)
    position_seconds: Mapped[float] = mapped_column(Float, default=0)
    duration: Mapped[float | None] = mapped_column(Float)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    lesson: Mapped[Lesson] = relationship(back_populates="progress")


class SyncState(Base):
    """Chave/valor: last_message_id, channel_id, last_report (JSON)..."""
    __tablename__ = "sync_state"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
