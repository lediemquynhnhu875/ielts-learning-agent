"""Word normalisation shared by the card store and the card-generation tool.

``normalize_word`` produces the ``srs_card.word_key`` used for duplicate detection.
It must stay equivalent to the SQL backfill in ``schema.sql``::

    lower(regexp_replace(btrim(word), '\\s+', ' ', 'g'))
"""
from __future__ import annotations

import re
import unicodedata

_WHITESPACE = re.compile(r"\s+")


def normalize_word(word: str) -> str:
    """Canonical key of a headword: NFKC, trimmed, single spaces, lower-case."""
    text = unicodedata.normalize("NFKC", word or "")
    return _WHITESPACE.sub(" ", text.strip()).lower()