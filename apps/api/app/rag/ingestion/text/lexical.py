"""N-gram extraction and the complete lexical-analysis pipeline."""

from __future__ import annotations

import re

from .normalize import normalize_text
from .stemming import _get_stemmer
from .stopwords import CONTRACTIONS, get_stopwords

# ─── N-Grams (Bigrams) ────────────────────────────────────────────────────────


def extract_ngrams(tokens: list[str], n: int = 2) -> list[str]:
    """Generate n-gram compound phrases from a list of clean tokens."""
    if len(tokens) < n:
        return []
    return [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - n + 1)]


# ─── Lexical Analysis & Tokenization ──────────────────────────────────────────


def lexical_analyze(
    text: str,
    stem: bool = True,
    is_query: bool = False,
    include_bigrams: bool = False,
) -> list[str]:
    """
    Complete lexical analysis pipeline:
      1. Text Normalization (cleaning, de-hyphenation) + index-time
         lowercasing and contraction expansion
      2. Token extraction (alphanumeric words, preserving hyphenated terms like 'n-gram')
      3. Stopword filtering (core or query-noise)
      4. Porter stemming (if stem=True)
      5. Optional bigram compound extraction (e.g. 'invert_file', 'data_structur')
    """
    clean_text = normalize_text(text)
    if not clean_text:
        return []
    lowered = clean_text.lower()
    for contraction, expansion in CONTRACTIONS.items():
        lowered = lowered.replace(contraction, expansion)
    clean_text = lowered

    # Match words and compound terms: letters, digits, and optional interior hyphens
    tokens = re.findall(r"\b[a-z0-9]+(?:-[a-z0-9]+)*\b", clean_text)

    # Use query noise filter when analyzing search queries
    stopwords = get_stopwords(include_query_noise=is_query)

    # Filter stopwords and very short noise (single character unless numeric/meaningful)
    filtered = [t for t in tokens if t not in stopwords and (len(t) > 1 or t.isdigit())]

    stemmed = [_get_stemmer().stem(t) for t in filtered] if stem else filtered

    if not include_bigrams or len(stemmed) < 2:
        return stemmed

    # Combine unigrams with bigrams for enhanced compound matching
    bigrams = extract_ngrams(stemmed, n=2)
    return stemmed + bigrams
