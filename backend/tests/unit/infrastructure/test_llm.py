from dataclasses import replace
from types import SimpleNamespace

import pytest

from ielts_agent.infrastructure.llm.config import Settings
from ielts_agent.infrastructure.llm.llm import LLMClient


def settings() -> Settings:
    return Settings(
        model="openai/test-model",
        api_base=None,
        timeout_seconds=10,
        temperature=0,
        max_tokens=100,
        cache_enabled=True,
        cache_ttl_seconds=60,
        cache_max_entries=10,
        langfuse_enabled=False,
        langfuse_public_key=None,
        langfuse_secret_key=None,
        langfuse_base_url="https://cloud.langfuse.com",
        langfuse_environment="test",
        langfuse_capture_inputs=False,
        langfuse_capture_outputs=False,
    )


def test_identical_requests_are_served_from_cache() -> None:
    calls = []

    def fake_completion(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            model="openai/test-model",
            choices=[SimpleNamespace(message=SimpleNamespace(content="Kế hoạch mẫu"))],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        )

    client = LLMClient(settings(), completion_fn=fake_completion)
    request = {
        "operation": "planner.generate",
        "messages": [{"role": "user", "content": "Lập kế hoạch học"}],
    }

    first = client.chat(**request)
    second = client.chat(**request)

    assert first.cached is False
    assert second.cached is True
    assert second.content == "Kế hoạch mẫu"
    assert len(calls) == 1
    assert calls[0]["base_url"] is None


def test_settings_loads_openrouter_key_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEYS", " key-one, ,key-two ")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fallback-key")

    config = Settings.from_env()

    assert config.openrouter_api_keys == ("key-one", "key-two")


class ProviderError(Exception):
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code


@pytest.mark.parametrize("error", [ProviderError(429), ProviderError(503), TimeoutError()])
def test_openrouter_retries_next_key_after_retryable_error(error: Exception) -> None:
    calls = []

    def fake_completion(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise error
        return SimpleNamespace(
            model="openrouter/google/gemma-3-12b-it",
            choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))],
            usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1, total_tokens=2),
        )

    config = replace(
        settings(),
        model="openrouter/google/gemma-3-12b-it",
        openrouter_api_keys=("key-one", "key-two"),
    )
    result = LLMClient(config, completion_fn=fake_completion).chat(
        operation="test.failover",
        messages=[{"role": "user", "content": "hello"}],
        use_cache=False,
    )

    assert result.content == "ok"
    assert [call["api_key"] for call in calls] == ["key-one", "key-two"]


def test_openrouter_does_not_retry_non_retryable_error() -> None:
    calls = []

    def fake_completion(**kwargs):
        calls.append(kwargs)
        raise ProviderError(400)

    config = replace(
        settings(),
        model="openrouter/google/gemma-3-12b-it",
        openrouter_api_keys=("key-one", "key-two"),
    )
    with pytest.raises(ProviderError):
        LLMClient(config, completion_fn=fake_completion).chat(
            operation="test.no_failover",
            messages=[{"role": "user", "content": "hello"}],
            use_cache=False,
        )

    assert [call["api_key"] for call in calls] == ["key-one"]

