"""Provider prompt caching (``cache_control`` breakpoints).

This is different from ``TTLCache`` in ``llm.py``, which caches whole *responses*
in RAM.  Prompt caching asks the provider to reuse the already-processed prompt
*prefix*, which cuts input cost and latency when the same long prefix is sent
again (e.g. the planner's regenerate step re-sends system + learner context).

- Anthropic / Gemini (also through OpenRouter) need explicit ``cache_control``
  markers: ``apply_prompt_cache`` adds them.
- OpenAI / DeepSeek cache automatically by prefix once the prompt is long enough
  (about 1024 tokens); nothing to mark, only keep the stable part first.
Providers ignore caching below their minimum prefix size (Anthropic Sonnet 1024
tokens, Haiku 2048), so short prompts simply see no benefit.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

_MARKER_MODELS = ("claude", "anthropic/", "gemini")


def supports_cache_control(model: str) -> bool:
    name = model.lower()
    return any(token in name for token in _MARKER_MODELS)


def _mark(message: Mapping[str, Any]) -> dict[str, Any]:
    out = dict(message)
    content = out.get("content")
    if isinstance(content, str):
        out["content"] = [
            {"type": "text", "text": content, "cache_control": {"type": "ephemeral"}}
        ]
    elif isinstance(content, list) and content and isinstance(content[-1], dict):
        blocks = [dict(b) if isinstance(b, dict) else b for b in content]
        blocks[-1].setdefault("cache_control", {"type": "ephemeral"})
        out["content"] = blocks
    return out


def apply_prompt_cache(
    messages: Sequence[Mapping[str, Any]], model: str, *, max_breakpoints: int = 2
) -> list[dict[str, Any]]:
    """Return a copy of *messages* with cache breakpoints on the stable prefix.

    Breakpoints go on the system message and the FIRST user message, i.e. the
    part that stays identical between a generate call and its retries.
    """
    if not supports_cache_control(model):
        return [dict(m) for m in messages]

    out: list[dict[str, Any]] = []
    used = 0
    seen_user = False
    for message in messages:
        role = message.get("role")
        mark = False
        if role == "system":
            mark = used < max_breakpoints
        elif role == "user" and not seen_user:
            seen_user = True
            mark = used < max_breakpoints
        if mark:
            out.append(_mark(message))
            used += 1
        else:
            out.append(dict(message))
    return out