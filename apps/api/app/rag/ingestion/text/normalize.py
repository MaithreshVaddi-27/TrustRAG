"""Unicode and PDF-artifact text normalization."""

from __future__ import annotations

import re
import unicodedata

# ─── Text Normalization ───────────────────────────────────────────────────────


def normalize_text(text: str) -> str:
    """
    Perform lexical normalization on raw text:
      - NFKD Unicode normalization
      - Stripping PDF bullet characters and non-printable symbols (e.g. \uf0d8, \u2022)
      - Repairing hyphenated line breaks (e.g. "docu-\\nment" -> "documentation")
      - Normalizing irregular whitespace
    Case, contractions, and wording are preserved so stored chunks and
    citations stay verbatim (P1-5). Index-time lowercasing/stemming lives in
    lexical_analyze, not here.
    """
    if not text:
        return ""

    # 1. Unicode NFKD normalization
    normalized = unicodedata.normalize("NFKD", text)

    # 2. Remove non-printable and private-use symbols (frequent in PDF slide bullets)
    normalized = re.sub(r"[\uf000-\uffff\u2022\u2023\u25cf\u25cb\u25aa\u25ab]", " ", normalized)

    # 3. Repair line-break hyphenations: "infor-\nmation" -> "information"
    normalized = re.sub(r"(\w+)-\s*\n\s*(\w+)", r"\1\2", normalized)

    # 4. Collapse excessive horizontal whitespace, but PRESERVE line breaks.
    # Load-bearing: section/table heuristics (chunking strategies) and header
    # detection (detect_chunk_zone) split on "\n". Collapsing newlines to
    # spaces silently disables all of them — and token output is identical
    # either way since the lexer treats every whitespace run as a separator.
    cleaned = re.sub(r"[ \t\r\f\v]+", " ", normalized)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned
