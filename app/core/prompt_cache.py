"""Provider prompt-cache markers shared by model clients and agents."""
from __future__ import annotations

from typing import Any, Mapping, Sequence

_MARKER_MODELS = ("claude", "anthropic/", "gemini")


def supports_cache_control(model: str) -> bool:
    """Whether *model* needs explicit Anthropic/Gemini cache markers."""
    return any(token in model.lower() for token in _MARKER_MODELS)


def _mark(message: Mapping[str, Any]) -> dict[str, Any]:
    out = dict(message)
    content = out.get("content")
    if isinstance(content, str):
        out["content"] = [{"type": "text", "text": content, "cache_control": {"type": "ephemeral"}}]
    elif isinstance(content, list) and content and isinstance(content[-1], dict):
        blocks = [dict(block) if isinstance(block, dict) else block for block in content]
        blocks[-1].setdefault("cache_control", {"type": "ephemeral"})
        out["content"] = blocks
    return out


def apply_prompt_cache(
    messages: Sequence[Mapping[str, Any]], model: str, *, max_breakpoints: int = 2
) -> list[dict[str, Any]]:
    """Copy messages and mark the stable system/first-user prefix when needed."""
    if not supports_cache_control(model):
        return [dict(message) for message in messages]
    out: list[dict[str, Any]] = []
    used = 0
    seen_user = False
    for message in messages:
        role = message.get("role")
        mark = role == "system" or (role == "user" and not seen_user)
        seen_user = seen_user or role == "user"
        if mark and used < max_breakpoints:
            out.append(_mark(message))
            used += 1
        else:
            out.append(dict(message))
    return out
