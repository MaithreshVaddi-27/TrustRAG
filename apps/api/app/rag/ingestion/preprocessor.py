"""Compatibility shim: the preprocessing API now lives in ``text/``.

Kept so existing ``from app.rag.ingestion.preprocessor import ...`` imports and
external references keep working. New code should import from
``app.rag.ingestion.text``.
"""

from app.rag.ingestion.text import (
    CONTRACTIONS,
    CORE_STOPWORDS,
    QUERY_NOISE_STOPWORDS,
    ZONE_WEIGHT_BOOSTS,
    PorterStemmer,
    ZoneType,
    detect_chunk_zone,
    extract_ngrams,
    get_stopwords,
    lexical_analyze,
    normalize_text,
    stem_word,
)

__all__ = [
    "CONTRACTIONS",
    "CORE_STOPWORDS",
    "QUERY_NOISE_STOPWORDS",
    "ZONE_WEIGHT_BOOSTS",
    "PorterStemmer",
    "ZoneType",
    "detect_chunk_zone",
    "extract_ngrams",
    "get_stopwords",
    "lexical_analyze",
    "normalize_text",
    "stem_word",
]
