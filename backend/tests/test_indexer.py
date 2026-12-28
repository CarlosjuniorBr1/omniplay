"""Testes da indexação (etapa 3) sem rede."""
from app.db import IndexEntry, Lesson, Material, Module, Submodule
from app.services.indexer import apply_records, get_state, summarize
from app.services.records import MessageRecord
from app.services.sync import format_summary

INDEX = """= 001 - Comece por aqui
#F0001

= 002 - Bônus MBA
#F0002 ... #F0004

= 004 - Encontros Ao Vivo
#F0005 #F0006
"""


def video(mid, text, **kw):
    return MessageRecord(id=mid, text=text, kind="video", duration=600.0, size=800_000_000,
                         mime_type="video/mp4", file_name=f"v{mid}.mp4", has_thumb=True, **kw)


def cap(tag, mod, sub, num, title):
    return f"#{tag} aula\n\n{mod}\n={sub}\n=={num:03d} - {title} - Indexado por @DevWorldHub"


RECORDS = [
    MessageRecord(1, "Bem-vindos!", "text"),
    MessageRecord(2, INDEX, "text"),
    video(10, cap("F0001", "001 - Comece por aqui", "001 - Boas vindas", 1, "Apresentação")),
    video(11, cap("F0003", "002 - Bônus MBA", "001 - Liderança", 2, "Times")),
    video(12, cap("F0002", "002 - Bônus MBA", "001 - Liderança", 1, "Introdução")),
    video(13, "#F0006\nEncontro de dezembro"),                    # fora do padrão -> índice
    video(14, cap("F0005", "004 - Encontros Ao Vivo", "001 - Clique para assistir", 14, "Carreira")),
    MessageRecord(15, "#F0002 material\nSlides", "document", size=1000, mime_type="application/pdf",
                  file_name="slides.pdf"),
    MessageRecord(16, "", "document", file_name="solto.zip"),     # não associável -> ignorado
    video(17, "vídeo sem nada"),                                   # sem hashtag
]


def test_full_indexing(db):
    rep = apply_records(db, RECORDS)
    assert rep.index_messages == 1
    assert rep.lessons_created == 6
    assert rep.materials == 1 and rep.ignored == 1
    assert get_state(db, "last_message_id") == "17"

    mods = db.query(Module).order_by(Module.number).all()
    assert [(m.number, m.name) for m in mods] == [
        (1, "Comece por aqui"), (2, "Bônus MBA"), (4, "Encontros Ao Vivo")]
    assert db.query(IndexEntry).count() == 6

    # ordem do curso = ordem da hashtag
    keys = [l.key for l in db.query(Lesson).order_by(Lesson.order)]
    assert keys == ["F0001", "F0002", "F0003", "F0005", "F0006", "MSG17"]

    l = db.query(Lesson).filter_by(key="F0005").one()
    assert l.title == "Carreira" and l.number == 14 and l.submodule.name == "Clique para assistir"
    assert l.matched and l.size == 800_000_000 and l.has_thumb

    tolerant = db.query(Lesson).filter_by(key="F0006").one()
    assert tolerant.module_number == 4 and tolerant.title == "Encontro de dezembro" and not tolerant.matched

    assert db.query(Submodule).filter_by(module_number=2).one().name == "Liderança"
    mat = db.query(Material).one()
    assert mat.lesson.key == "F0002" and mat.module_number == 2

    assert {u.message_id for u in rep.unmatched} == {13, 17}


def test_incremental_and_duplicates(db):
    apply_records(db, RECORDS)
    # re-upload da F0003 numa mensagem mais nova: atualiza a mesma aula
    rep = apply_records(db, [video(20, cap("F0003", "002 - Bônus MBA", "001 - Liderança", 2, "Times v2"))])
    assert rep.lessons_created == 0 and rep.lessons_updated == 1
    l = db.query(Lesson).filter_by(key="F0003").one()
    assert l.message_id == 20 and l.title == "Times v2"
    # mensagem mais velha com a mesma hashtag é ignorada
    rep = apply_records(db, [video(5, cap("F0003", "002 - Bônus MBA", "001 - X", 2, "velha"))])
    assert rep.ignored == 1 and db.query(Lesson).filter_by(key="F0003").one().title == "Times v2"
    assert get_state(db, "last_message_id") == "20"


def test_index_arriving_after_videos_fixes_orphans(db):
    apply_records(db, [video(10, "#F0006\nEncontro")])
    assert db.query(Lesson).one().module_number is None
    apply_records(db, [MessageRecord(30, INDEX, "text")])
    assert db.query(Lesson).one().module_number == 4


def test_modules_without_lessons_still_listed(db):
    apply_records(db, [MessageRecord(2, INDEX, "text")])
    summ = summarize(db)
    assert [m["number"] for m in summ["modules"]] == [1, 2, 4]
    assert summ["lessons_total"] == 0
    assert summ["missing_from_channel"] == ["F0001", "F0002", "F0003", "F0004", "F0005", "F0006"]


def test_summary_text(db):
    rep = apply_records(db, RECORDS)
    text = format_summary({"report": rep.to_dict(), "summary": summarize(db), "thumbs_downloaded": 0})
    assert "3 módulo(s), 6 aula(s)" in text
    assert "002 - Bônus MBA" in text
    assert "Sem módulo" in text
    assert "No índice mas sem vídeo no canal (1): F0004" in text
    assert "Mensagens sem match no padrão: 2" in text
