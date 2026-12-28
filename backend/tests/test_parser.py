"""Testes do parser (etapa 2), usando os exemplos da SPEC."""
import pytest

from app.parser import (
    build_index_lookup, clean_title, extract_hashtags, is_index_message,
    merge_indexes, normalize_hashtag, parse_caption, parse_index, resolve_lesson,
)

INDEX_TEXT = """\
= 001 - Comece por aqui
#F0001

= 002 - Bônus MBA
#F0002 #F0003 #F0004 ... #F0047

= 004 - Encontros Ao Vivo
#F0048 #F0049 ... #F0079

= 005 - Fundamentos de Arquitetura de solução
#F0080 ... #F0166

= 006 - System Design e Design Docs
#F0167 ... #F0228
"""

CAPTION = """\
#F0065 aula

004 - Encontros Ao Vivo
=001 - Clique para assistir
==014 - Carreira na Microsoft e Arquitetura de Solução na Azure - Indexado por @DevWorldHub
"""


# ---------------------------------------------------------------- hashtags
@pytest.mark.parametrize("raw,expected", [("#F0065", "F0065"), ("f65", "F0065"), ("#f1", "F0001")])
def test_normalize_hashtag(raw, expected):
    assert normalize_hashtag(raw) == expected


def test_normalize_hashtag_invalid():
    with pytest.raises(ValueError):
        normalize_hashtag("#X0001")


def test_extract_hashtags_dedup_and_order():
    assert extract_hashtags("#F0003 texto #F0001 #F0003") == ["F0003", "F0001"]


# ---------------------------------------------------------------- índice
def test_parse_index_modules_in_order():
    mods = parse_index(INDEX_TEXT)
    assert [(m.number, m.name) for m in mods] == [
        (1, "Comece por aqui"),
        (2, "Bônus MBA"),
        (4, "Encontros Ao Vivo"),           # 003 não existe: ok
        (5, "Fundamentos de Arquitetura de solução"),
        (6, "System Design e Design Docs"),
    ]


def test_parse_index_expands_ranges():
    mods = {m.number: m for m in parse_index(INDEX_TEXT)}
    assert mods[1].hashtags == ["F0001"]
    assert mods[2].hashtags[:3] == ["F0002", "F0003", "F0004"]
    assert mods[2].hashtags[-1] == "F0047" and len(mods[2].hashtags) == 46
    assert len(mods[4].hashtags) == 32        # F0048..F0079
    assert len(mods[5].hashtags) == 87        # F0080..F0166
    assert mods[6].hashtags[0] == "F0167" and mods[6].hashtags[-1] == "F0228"
    total = sum(len(m.hashtags) for m in mods.values())
    assert total == 228


def test_parse_index_explicit_list_and_unicode_ellipsis():
    mods = parse_index("= 010 - X\n#F0001 #F0002\n#F0003…#F0005")
    assert mods[0].hashtags == ["F0001", "F0002", "F0003", "F0004", "F0005"]


def test_is_index_message():
    assert is_index_message(INDEX_TEXT)
    assert not is_index_message(CAPTION)
    assert not is_index_message("Bem-vindos ao curso!")


def test_merge_indexes_split_messages():
    a = parse_index("= 001 - A\n#F0001 #F0002")
    b = parse_index("= 002 - B\n#F0003\n= 001 - A (novo nome)\n#F0004")
    merged = merge_indexes(a, b)
    assert [(m.number, m.name, m.hashtags) for m in merged] == [
        (1, "A (novo nome)", ["F0001", "F0002", "F0004"]),
        (2, "B", ["F0003"]),
    ]


# ---------------------------------------------------------------- legenda
def test_parse_caption_spec_example():
    pc = parse_caption(CAPTION)
    assert pc.hashtag == "F0065"
    assert (pc.module_number, pc.module_name) == (4, "Encontros Ao Vivo")
    assert (pc.submodule_number, pc.submodule_name) == (1, "Clique para assistir")
    assert pc.lesson_number == 14
    assert pc.title == "Carreira na Microsoft e Arquitetura de Solução na Azure"
    assert pc.matched


@pytest.mark.parametrize("raw,expected", [
    ("Aula 1 - Indexado por @DevWorldHub", "Aula 1"),
    ("Aula 1 – indexado por @x_y", "Aula 1"),
    ("Aula 1 | via @canal", "Aula 1"),
    ("Aula 1 - @canal", "Aula 1"),
    ("Design - Parte 2", "Design - Parte 2"),
])
def test_clean_title(raw, expected):
    assert clean_title(raw) == expected


def test_parse_caption_crlf_and_spaces():
    pc = parse_caption("#F0002 aula\r\n\r\n  002 -  Bônus MBA \r\n= 003 - Sub\r\n== 001 -   Intro  ")
    assert (pc.module_number, pc.submodule_number, pc.lesson_number, pc.title) == (2, 3, 1, "Intro")


def test_parse_caption_empty():
    pc = parse_caption(None)
    assert pc.hashtag is None and not pc.matched


# ---------------------------------------------------------------- resolução tolerante
@pytest.fixture
def lookup():
    return build_index_lookup(parse_index(INDEX_TEXT))


def test_resolve_full_caption_uses_index_name(lookup):
    d = resolve_lesson(CAPTION, lookup)
    assert d.matched and d.problems == []
    assert d.order == 65 and d.module.number == 4 and d.module.name == "Encontros Ao Vivo"
    assert d.title.startswith("Carreira na Microsoft")


def test_resolve_out_of_pattern_uses_index(lookup):
    d = resolve_lesson("#F0100\nIntrodução a nuvem", lookup)
    assert not d.matched
    assert d.module.number == 5
    assert d.title == "Introdução a nuvem"
    assert "módulo obtido pelo índice" in d.problems


def test_resolve_only_hashtag(lookup):
    d = resolve_lesson("#F0200", lookup)
    assert d.module.number == 6 and d.title == "Aula #F0200"


def test_resolve_falls_back_to_file_name(lookup):
    d = resolve_lesson("#F0200 aula", lookup, file_name="02 - Design Doc.mp4")
    assert d.title == "02 - Design Doc"


def test_resolve_unknown_everything():
    d = resolve_lesson("vídeo solto", {})
    assert d.hashtag is None and d.module is None
    assert "sem hashtag #Fxxxx" in d.problems and "módulo desconhecido" in d.problems


def test_resolve_conflict_caption_vs_index(lookup):
    d = resolve_lesson("#F0001\n009 - Outro\n==001 - X", lookup)
    assert d.module.number == 9
    assert any("índice diz 1" in p for p in d.problems)
