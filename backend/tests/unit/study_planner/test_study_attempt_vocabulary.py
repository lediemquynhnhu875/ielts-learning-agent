from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from ielts_agent.modules.study_planner.study_api import StudyRuntime


@pytest.mark.parametrize("selected", ["", "renewable energy"])
def test_suggest_vocabulary_parses_llm_response(selected):
    runtime = StudyRuntime.__new__(StudyRuntime)
    runtime.connect = MagicMock()
    connection = runtime.connect.return_value.__enter__.return_value
    connection.execute.return_value.fetchone.return_value = {
        "text_or_transcript": "Renewable energy is important."
    }
    runtime.llm = MagicMock()
    runtime.llm.chat.return_value = SimpleNamespace(
        content='```json\n{"cards": [{"word": "renewable energy", '
        '"meaning": "energy from renewable sources"}]}\n```'
    )

    result = runtime.suggest_attempt_vocabulary("learner", "attempt", "B2", selected)

    assert result["cards"][0]["word"] == "renewable energy"
    prompt = runtime.llm.chat.call_args.kwargs["messages"][0]["content"]
    assert "CEFR B2" in prompt
    assert selected in prompt
