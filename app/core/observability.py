"""Best-effort Langfuse instrumentation without making telemetry a dependency."""

from __future__ import annotations

import logging
from contextlib import contextmanager, nullcontext
from typing import Any, Iterator

from .config import Settings

logger = logging.getLogger(__name__)


class LangfuseTracer:
    """Creates nested Langfuse spans when configured, otherwise does nothing."""

    def __init__(self, settings: Settings) -> None:
        self._client: Any | None = None
        if not settings.langfuse_enabled:
            return
        if not (settings.langfuse_public_key and settings.langfuse_secret_key):
            logger.warning("Langfuse is enabled but its credentials are missing; tracing is off")
            return
        try:
            from langfuse import Langfuse

            self._client = Langfuse(
                public_key=settings.langfuse_public_key,
                secret_key=settings.langfuse_secret_key,
                base_url=settings.langfuse_base_url,
                environment=settings.langfuse_environment,
            )
        except Exception:
            logger.exception("Could not initialize Langfuse; continuing without tracing")

    @property
    def enabled(self) -> bool:
        return self._client is not None

    @contextmanager
    def request(
        self,
        *,
        name: str,
        input_payload: dict[str, Any],
        user_id: str | None,
        session_id: str | None,
        metadata: dict[str, Any],
    ) -> Iterator[Any]:
        if self._client is None:
            with nullcontext(None) as no_trace:
                yield no_trace
            return
        try:
            from langfuse import propagate_attributes

            attributes: dict[str, Any] = {"metadata": metadata, "trace_name": name}
            if user_id:
                attributes["user_id"] = user_id
            if session_id:
                attributes["session_id"] = session_id
            observation = self._client.start_as_current_observation(
                as_type="span", name=name, input=input_payload
            )
        except Exception:
            logger.exception("Langfuse request trace failed")
            with nullcontext(None) as no_trace:
                yield no_trace
            return

        # Do not catch exceptions from the request body: those are application
        # errors and must propagate to the caller unchanged.
        with observation as root:
            with propagate_attributes(**attributes):
                yield root

    @contextmanager
    def generation(
        self,
        *,
        name: str,
        model: str,
        input_payload: dict[str, Any],
        metadata: dict[str, Any],
    ) -> Iterator[Any]:
        if self._client is None:
            with nullcontext(None) as no_generation:
                yield no_generation
            return
        try:
            observation = self._client.start_as_current_observation(
                as_type="generation",
                name=name,
                model=model,
                input=input_payload,
                metadata=metadata,
            )
        except Exception:
            logger.exception("Langfuse generation trace failed")
            with nullcontext(None) as no_generation:
                yield no_generation
            return

        # As above, preserve model/provider errors from the wrapped code.
        with observation as generation:
            yield generation

    def cache_event(self, *, hit: bool, key_prefix: str, metadata: dict[str, Any]) -> None:
        if self._client is None:
            return
        try:
            with self._client.start_as_current_observation(
                as_type="span",
                name="llm.cache",
                metadata={"cache_hit": hit, "cache_key_prefix": key_prefix, **metadata},
            ):
                pass
        except Exception:
            logger.exception("Langfuse cache trace failed")

    def flush(self) -> None:
        if self._client is not None:
            try:
                self._client.flush()
            except Exception:
                logger.exception("Could not flush Langfuse events")

