"""Environment-only provider credentials and local service configuration."""

from dataclasses import dataclass, field
import os

from dotenv import load_dotenv


@dataclass
class Settings:
    provider: str = "openai"
    generator_model: str | None = None
    solver_provider: str | None = None
    solver_model: str | None = None
    openai_api_key: str = field(default="", repr=False)
    deepseek_api_key: str = field(default="", repr=False)
    database_url: str = field(default="postgresql://ielts:ielts_dev_password@localhost:55432/ielts", repr=False)
    api_token: str = field(default="", repr=False)
    timeout_seconds: float = 120

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(override=False)
        return cls(
            provider=os.getenv("PROVIDER", "openai"),
            generator_model=os.getenv("GENERATOR_MODEL") or None,
            solver_provider=os.getenv("SOLVER_PROVIDER") or None,
            solver_model=os.getenv("SOLVER_MODEL") or None,
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            deepseek_api_key=os.getenv("DEEPSEEK_API_KEY", ""),
            database_url=os.getenv("DATABASE_URL", cls.__dataclass_fields__["database_url"].default),
            api_token=os.getenv("API_TOKEN", ""),
            timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "120")),
        )

    def agent_config(self, role: str = "generator") -> tuple[str, str, str, str]:
        if role not in {"generator", "solver"}:
            raise ValueError("LLM role must be generator or solver")
        provider = self.provider if role != "solver" else self.solver_provider or self.provider
        if provider not in {"openai", "deepseek"}:
            raise ValueError("PROVIDER and SOLVER_PROVIDER must be openai or deepseek")
        default = "gpt-4.1-mini" if provider == "openai" else "deepseek-flash"
        model = (self.solver_model if role == "solver" else self.generator_model) or default
        key = self.openai_api_key if provider == "openai" else self.deepseek_api_key
        base_url = "https://api.openai.com/v1" if provider == "openai" else "https://api.deepseek.com"
        return provider, model, key, base_url
