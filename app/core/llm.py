"""The only module agents should use to call a chat model."""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from threading import Lock
from typing import Any, Callable, Mapping, Sequence

from .cache import TTLCache
from .config import Settings
from .observability import LangfuseTracer
from .prompt_cache import apply_prompt_cache

logger = logging.getLogger(__name__)
Message = Mapping[str, Any]
CompletionFn = Callable[..., Any]


@dataclass(frozen=True, slots=True)
class LLMResult:
    content: str
    model: str
    usage: Mapping[str, int]
    cached: bool
    prompt_cached_tokens: int = 0  # input tokens served from the provider's prompt cache


class LLMClient:
    """Provider-independent, cached and observable LiteLLM chat client.

    `operation` should identify the caller, e.g. ``planner.generate`` or
    ``writing-agent.grade``. It becomes a Langfuse trace name and a cache-key
    namespace, which prevents accidental reuse across unrelated prompts.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        completion_fn: CompletionFn | None = None,
        cache: TTLCache[LLMResult] | None = None,
        tracer: LangfuseTracer | None = None,
    ) -> None:
        self._settings = settings
        self._completion = completion_fn or self._load_litellm_completion()
        self._cache = cache or TTLCache[LLMResult](
            max_entries=settings.cache_max_entries,
            ttl_seconds=settings.cache_ttl_seconds,
        )
        self._tracer = tracer or LangfuseTracer(settings)
        configured_keys = getattr(settings, "openrouter_api_keys", ())
        self._openrouter_api_keys = (
            tuple(configured_keys)
            if isinstance(configured_keys, (tuple, list))
            else ()
        )
        self._openrouter_key_index = 0
        self._openrouter_key_lock = Lock()

    @staticmethod
    def _load_litellm_completion() -> CompletionFn:
        try:
            from litellm import completion
        except ImportError as error:
            raise RuntimeError(
                "LiteLLM is not installed. Run `pip install -e .` first."
            ) from error
        return completion

    def chat(
        self,
        *,
        operation: str,
        messages: Sequence[Message],
        user_id: str | None = None,
        session_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        use_cache: bool = True,
        prompt_cache: bool = False,
        **provider_params: Any,
    ) -> LLMResult:
        """Call LiteLLM and return normalized text, usage, and cache state.

        Do not pass streaming requests here: they are intentionally unsupported
        because a stream cannot be safely reused by this response cache.
        """
        if not operation.strip():
            raise ValueError("operation is required")
        if not messages:
            raise ValueError("messages must not be empty")
        if provider_params.pop("stream", False):
            raise ValueError("Streaming is not supported by the cached chat client")

        effective_model = model or self._settings.model
        effective_temperature = (
            self._settings.temperature if temperature is None else temperature
        )
        effective_max_tokens = self._settings.max_tokens if max_tokens is None else max_tokens
        if prompt_cache:
            # Provider-side prompt caching (cache_control breakpoints); see prompt_cache.py.
            messages = apply_prompt_cache(messages, effective_model)
        trace_metadata = {"operation": operation, **dict(metadata or {})}
        request_input = self._safe_input(messages)
        cache_key = self._cache_key(
            operation=operation,
            model=effective_model,
            messages=messages,
            temperature=effective_temperature,
            max_tokens=effective_max_tokens,
            provider_params=provider_params,
        )

        with self._tracer.request(
            name=operation,
            input_payload=request_input,
            user_id=user_id,
            session_id=session_id,
            metadata=trace_metadata,
        ) as trace:
            cache_allowed = use_cache and self._settings.cache_enabled
            cached = self._cache.get(cache_key) if cache_allowed else None
            self._tracer.cache_event(
                hit=cached is not None,
                key_prefix=cache_key[:12],
                metadata={"operation": operation, "cache_enabled": cache_allowed},
            )
            logger.info(
                "llm.cache %s operation=%s model=%s",
                "hit" if cached else "miss",
                operation,
                effective_model,
            )
            if cached is not None:
                result = LLMResult(
                    content=cached.content,
                    model=cached.model,
                    usage=cached.usage,
                    cached=True,
                )
                if trace is not None:
                    trace.update(output={"cached": True, "model": result.model})
                return result

            with self._tracer.generation(
                name="litellm.chat",
                model=effective_model,
                input_payload=request_input,
                metadata={"operation": operation, "cache_key_prefix": cache_key[:12]},
            ) as generation:
                try:
                    response = self._complete_with_failover(
                        model=effective_model,
                        messages=list(messages),
                        temperature=effective_temperature,
                        max_tokens=effective_max_tokens,
                        provider_params=provider_params,
                        operation=operation,
                    )
                    result = self._to_result(response, default_model=effective_model)
                    logger.info(
                        "llm.call success operation=%s model=%s input_tokens=%s output_tokens=%s cached_input_tokens=%s",
                        operation,
                        result.model,
                        result.usage["input_tokens"],
                        result.usage["output_tokens"],
                        result.prompt_cached_tokens,
                    )
                except Exception as error:
                    if generation is not None:
                        generation.update(level="ERROR", status_message=type(error).__name__)
                    logger.exception("llm.call failed operation=%s model=%s", operation, effective_model)
                    raise

                if generation is not None:
                    generation.update(
                        output=self._safe_output(result.content),
                        usage_details=dict(result.usage),
                    )
                if trace is not None:
                    trace.update(output={"cached": False, "model": result.model})

            if cache_allowed:
                self._cache.set(cache_key, result)
            return result

    def flush(self) -> None:
        """Flush queued telemetry during graceful application shutdown."""
        self._tracer.flush()

    def _complete_with_failover(
        self,
        *,
        model: str,
        messages: list[Message],
        temperature: float,
        max_tokens: int,
        provider_params: Mapping[str, Any],
        operation: str,
    ) -> Any:
        """Call LiteLLM, rotating an OpenRouter key only after a retryable failure."""
        if not model.startswith("openrouter/") or not self._openrouter_api_keys:
            return self._completion(
                model=model,
                messages=messages,
                base_url=self._settings.api_base,
                timeout=self._settings.timeout_seconds,
                temperature=temperature,
                max_tokens=max_tokens,
                **provider_params,
            )

        with self._openrouter_key_lock:
            start_index = self._openrouter_key_index

        key_count = len(self._openrouter_api_keys)
        for attempt in range(key_count):
            key_index = (start_index + attempt) % key_count
            call_params = dict(provider_params)
            # The managed pool owns key selection; do not let a caller pin a
            # different key for an individual request.
            call_params["api_key"] = self._openrouter_api_keys[key_index]
            try:
                response = self._completion(
                    model=model,
                    messages=messages,
                    base_url=self._settings.api_base,
                    timeout=self._settings.timeout_seconds,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **call_params,
                )
            except Exception as error:
                retryable = self._is_retryable_openrouter_error(error)
                if retryable:
                    # Also advance after the final failed attempt, so a later
                    # request does not begin with the same unhealthy key.
                    self._advance_openrouter_key(failed_index=key_index)
                if not retryable or attempt == key_count - 1:
                    raise
                logger.warning(
                    "llm.call retrying operation=%s model=%s key_attempt=%d/%d reason=%s",
                    operation,
                    model,
                    attempt + 1,
                    key_count,
                    type(error).__name__,
                )
                continue

            # Preserve the successful key as the active one for later calls.
            with self._openrouter_key_lock:
                self._openrouter_key_index = key_index
            return response

        raise RuntimeError("OpenRouter key failover ended without a completion attempt")

    def _advance_openrouter_key(self, *, failed_index: int) -> None:
        with self._openrouter_key_lock:
            if self._openrouter_key_index == failed_index:
                self._openrouter_key_index = (failed_index + 1) % len(self._openrouter_api_keys)

    @staticmethod
    def _is_retryable_openrouter_error(error: Exception) -> bool:
        """Identify the provider failures for which another key may help."""
        if isinstance(error, TimeoutError):
            return True

        error_name = type(error).__name__.lower()
        if "timeout" in error_name:
            return True

        status_code = getattr(error, "status_code", None) or getattr(error, "status", None)
        response = getattr(error, "response", None)
        if status_code is None and response is not None:
            status_code = getattr(response, "status_code", None)
        try:
            status_code = int(status_code)
        except (TypeError, ValueError):
            return False
        return status_code == 429 or 500 <= status_code <= 599

    def _safe_input(self, messages: Sequence[Message]) -> dict[str, Any]:
        if self._settings.langfuse_capture_inputs:
            return {"messages": list(messages)}
        return {
            "message_count": len(messages),
            "message_digest": self._digest(messages),
        }

    def _safe_output(self, content: str) -> dict[str, Any]:
        if self._settings.langfuse_capture_outputs:
            return {"content": content}
        return {"content_digest": self._digest(content), "content_length": len(content)}

    @staticmethod
    def _to_result(response: Any, *, default_model: str) -> LLMResult:
        content = response.choices[0].message.content or ""
        usage_obj = getattr(response, "usage", None)
        usage = {
            "input_tokens": int(getattr(usage_obj, "prompt_tokens", 0) or 0),
            "output_tokens": int(getattr(usage_obj, "completion_tokens", 0) or 0),
            "total_tokens": int(getattr(usage_obj, "total_tokens", 0) or 0),
        }
        details = getattr(usage_obj, "prompt_tokens_details", None)
        prompt_cached = LLMClient._token_count(getattr(details, "cached_tokens", 0)) or (
            LLMClient._token_count(getattr(usage_obj, "cache_read_input_tokens", 0))
        )
        return LLMResult(
            content=str(content),
            model=str(getattr(response, "model", None) or default_model),
            usage=usage,
            cached=False,
            prompt_cached_tokens=prompt_cached,
        )

    @staticmethod
    def _token_count(value: Any) -> int:
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    @classmethod
    def _cache_key(cls, **payload: Any) -> str:
        normalized = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
        return cls._digest(normalized)

    @staticmethod
    def _digest(value: Any) -> str:
        raw = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()