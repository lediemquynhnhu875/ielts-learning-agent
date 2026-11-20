"""Environment-backed configuration for the shared LLM gateway."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


def _as_bool(value: str | None, *, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_csv(value: str | None) -> tuple[str, ...]:
    """Parse a comma-separated secret list without retaining blank values."""
    if not value:
        return ()
    return tuple(item.strip() for item in value.split(",") if item.strip())


@dataclass(frozen=True, slots=True)
class Settings:
    model: str
    api_base: str | None
    timeout_seconds: float
    temperature: float
    max_tokens: int
    cache_enabled: bool
    cache_ttl_seconds: int
    cache_max_entries: int
    langfuse_enabled: bool
    langfuse_public_key: str | None
    langfuse_secret_key: str | None
    langfuse_base_url: str
    langfuse_environment: str
    langfuse_capture_inputs: bool
    langfuse_capture_outputs: bool
    # Optional for LLM-only unit tests; mandatory when constructing UC-05/UC-06.
    database_url: str | None = None
    # Used only when the configured model starts with ``openrouter/``.  The
    # singular key remains supported for normal LiteLLM/OpenRouter setups.
    openrouter_api_keys: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> "Settings":
        """Load local .env values without overwriting real environment variables."""
        load_dotenv(override=False)
        openrouter_api_keys = _as_csv(os.getenv("OPENROUTER_API_KEYS"))
        if not openrouter_api_keys:
            openrouter_api_keys = _as_csv(os.getenv("OPENROUTER_API_KEY"))

        return cls(
            model=os.getenv("LLM_MODEL", "openai/gpt-4.1-mini"),
            api_base=os.getenv("LLM_API_BASE") or None,
            timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "45")),
            temperature=float(os.getenv("LLM_TEMPERATURE", "0.2")),
            max_tokens=int(os.getenv("LLM_MAX_TOKENS", "1200")),
            cache_enabled=_as_bool(os.getenv("LLM_CACHE_ENABLED"), default=True),
            cache_ttl_seconds=int(os.getenv("LLM_CACHE_TTL_SECONDS", "900")),
            cache_max_entries=int(os.getenv("LLM_CACHE_MAX_ENTRIES", "500")),
            langfuse_enabled=_as_bool(os.getenv("LANGFUSE_ENABLED"), default=False),
            langfuse_public_key=os.getenv("LANGFUSE_PUBLIC_KEY") or None,
            langfuse_secret_key=os.getenv("LANGFUSE_SECRET_KEY") or None,
            langfuse_base_url=os.getenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com"),
            langfuse_environment=os.getenv("LANGFUSE_ENVIRONMENT", "development"),
            langfuse_capture_inputs=_as_bool(
                os.getenv("LANGFUSE_CAPTURE_INPUTS"), default=False
            ),
            langfuse_capture_outputs=_as_bool(
                os.getenv("LANGFUSE_CAPTURE_OUTPUTS"), default=False
            ),
            database_url=os.getenv("DATABASE_URL") or None,
            openrouter_api_keys=openrouter_api_keys,
        )

