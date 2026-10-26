"""Environment-only provider credentials and item-generation configuration."""

from dataclasses import dataclass, field
import os

from dotenv import load_dotenv


@dataclass
class Settings:
    provider: str = "openai"
    generator_model: str | None = None
    openai_api_key: str = field(default="", repr=False)
    deepseek_api_key: str = field(default="", repr=False)
    timeout_seconds: float = 120

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(override=False)
        return cls(
            provider=os.getenv("PROVIDER", "openai"),
            generator_model=os.getenv("GENERATOR_MODEL") or None,
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            deepseek_api_key=os.getenv("DEEPSEEK_API_KEY", ""),
            timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "120")),
        )

    def agent_config(self, role: str = "generator") -> tuple[str, str, str, str]:
        if role != "generator":
            raise ValueError("LLM role must be generator")
        provider = self.provider
        if provider not in {"openai", "deepseek"}:
            raise ValueError("PROVIDER must be openai or deepseek")
        default = "gpt-4.1-mini" if provider == "openai" else "deepseek-flash"
        model = self.generator_model or default
        key = self.openai_api_key if provider == "openai" else self.deepseek_api_key
        base_url = "https://api.openai.com/v1" if provider == "openai" else "https://api.deepseek.com"
        return provider, model, key, base_url
