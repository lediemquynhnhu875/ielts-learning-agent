"""Validators for LLM-generated vocabulary cards (UC-06).

``example_contains_word`` implements acceptance criterion 3: every example sentence
must contain the target word or a valid morphological variant of it.
"""
from __future__ import annotations

import re

_TOKEN = re.compile(r"[^\W\d_]+", re.UNICODE)
_MIN_TOKEN = 3   # ignore articles/prepositions of multi-word headwords ("a", "of", "in")

_SUFFIXES = (
    "ations", "ation", "ments", "ment", "ities", "ity", "ness", "ions", "ion", "ingly",
    "ing", "ied", "ies", "ed", "es", "s", "d", "ers", "er", "ors", "or", "ly", "al",
    "ive", "ous", "able", "ible", "ful", "ize", "ise",
)

# Common irregular forms that suffix stripping cannot reach.
_IRREGULAR: dict[str, set[str]] = {
    "make": {"made"}, "do": {"did", "done"}, "take": {"took", "taken"}, "give": {"gave", "given"},
    "go": {"went", "gone"}, "get": {"got", "gotten"}, "have": {"had"}, "be": {"was", "were", "been"},
    "see": {"saw", "seen"}, "know": {"knew", "known"}, "think": {"thought"}, "bring": {"brought"},
    "build": {"built"}, "buy": {"bought"}, "choose": {"chose", "chosen"}, "begin": {"began", "begun"},
    "grow": {"grew", "grown"}, "hold": {"held"}, "lead": {"led"}, "lose": {"lost"},
    "pay": {"paid"}, "run": {"ran"}, "say": {"said"}, "set": set(), "spend": {"spent"},
    "teach": {"taught"}, "write": {"wrote", "written"}, "rise": {"rose", "risen"},
    "child": {"children"}, "person": {"people"},
}
_IRREGULAR_LOOKUP: dict[str, str] = {
    form: base for base, forms in _IRREGULAR.items() for form in forms
}


def _tokens(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN.findall(text or "")]


def _forms(token: str) -> set[str]:
    """Candidate base forms of *token* (suffix stripping with e/y/doubling repairs)."""
    out = {token}
    base_irregular = _IRREGULAR_LOOKUP.get(token)
    if base_irregular:
        out.add(base_irregular)
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            base = token[: -len(suffix)]
            out.update({base, base + "e"})
            if suffix in ("ied", "ies"):
                out.add(base + "y")
            if len(base) >= 4 and base[-1] == base[-2]:
                out.add(base[:-1])
    return out


def tokens_match(a: str, b: str) -> bool:
    """True if *a* and *b* are the same word or plausible inflections/derivations."""
    if a == b or _forms(a) & _forms(b):
        return True
    shorter = min(len(a), len(b))
    common = 0
    for x, y in zip(a, b):
        if x != y:
            break
        common += 1
    return common >= max(5, shorter - 1)


def example_contains_word(example: str, word: str) -> bool:
    """Does *example* contain every content token of *word* (or a valid variant)?"""
    example_tokens = _tokens(example)
    wanted = [t for t in _tokens(word) if len(t) >= _MIN_TOKEN] or _tokens(word)
    if not wanted:
        return False
    return all(any(tokens_match(w, e) for e in example_tokens) for w in wanted)