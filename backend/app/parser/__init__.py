"""Parser das legendas do canal e da mensagem de índice."""
from .caption import ParsedCaption, clean_title, parse_caption
from .hashtags import extract_hashtags, hashtag_number, normalize_hashtag
from .index import IndexModule, is_index_message, merge_indexes, parse_index
from .resolve import LessonDraft, ModuleRef, build_index_lookup, resolve_lesson

__all__ = [
    "IndexModule", "LessonDraft", "build_index_lookup", "ModuleRef", "ParsedCaption",
    "clean_title", "extract_hashtags", "hashtag_number", "is_index_message",
    "merge_indexes", "normalize_hashtag", "parse_caption", "parse_index", "resolve_lesson",
]
