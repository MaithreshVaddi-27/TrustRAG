"""Text preprocessing, lexical analysis, zoning and stemming.

Split out of the former single-module ``preprocessor.py``; that module
re-exports this public API so existing imports keep working.
"""

from .lexical import extract_ngrams, lexical_analyze
from .normalize import normalize_text
from .stemming import PorterStemmer, stem_word
from .stopwords import CONTRACTIONS, CORE_STOPWORDS, QUERY_NOISE_STOPWORDS, get_stopwords
from .zones import ZONE_WEIGHT_BOOSTS, ZoneType, detect_chunk_zone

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
