"""Manual smoke test: `python -m ielts_agent.modules.study_planner.demo` after filling .env."""

import logging

from ielts_agent.infrastructure.llm.config import Settings
from ielts_agent.infrastructure.llm.llm import LLMClient

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

client = LLMClient(Settings.from_env())
result = client.chat(
    operation="planner.smoke-test",
    user_id="demo-learner",
    messages=[{"role": "user", "content": "Say hello in Vietnamese in one sentence."}],
    metadata={"agent": "study-planner"},
)
print(result.content)
print(f"model={result.model} cached={result.cached} usage={dict(result.usage)}")
client.flush()

