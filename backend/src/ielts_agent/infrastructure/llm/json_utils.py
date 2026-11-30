"""Shared helpers for pulling JSON out of LLM responses (used by UC-05 and UC-06)."""
from __future__ import annotations

import json
import re
from typing import Any

_FENCE_RE = re.compile(r"```[a-zA-Z0-9_-]*\s*(.*?)```", re.DOTALL)
_DECODER = json.JSONDecoder()


def extract_json(
    text: str,
    *,
    expect: type | tuple[type, ...] = (dict, list),
) -> Any:
    """Return the first JSON value in *text* whose type matches *expect*.

    Handles the usual LLM noise: markdown fences, a sentence before/after the
    JSON, or stray braces in prose. Fenced blocks are tried first, then the raw
    text. ``json.JSONDecoder.raw_decode`` is used at every ``{`` / ``[`` so
    nested braces and brackets inside strings are handled correctly.

    Args:
        text:   Raw LLM output.
        expect: Accepted top-level type(s), e.g. ``dict`` or ``(dict, list)``.

    Raises:
        ValueError: if no matching JSON value can be found.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("LLM response is empty")

    candidates = [m.group(1) for m in _FENCE_RE.finditer(text)]
    candidates.append(text)

    for candidate in candidates:
        for start, char in enumerate(candidate):
            if char not in "{[":
                continue
            try:
                value, _ = _DECODER.raw_decode(candidate, start)
            except json.JSONDecodeError:
                continue
            if isinstance(value, expect):
                return value

    expected = expect if isinstance(expect, tuple) else (expect,)
    names = " or ".join("object" if t is dict else "array" if t is list else t.__name__ for t in expected)
    raise ValueError(f"No valid JSON {names} found in LLM response")