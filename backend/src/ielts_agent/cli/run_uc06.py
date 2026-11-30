import os, sys, json
from dotenv import load_dotenv
load_dotenv(override=True)

from ielts_agent.infrastructure.llm.config import Settings
from ielts_agent.infrastructure.llm.llm import LLMClient
from ielts_agent.modules.study_planner.db.repositories import PostgresSRSCardStore
from ielts_agent.modules.srs.tools import SRSTools
from ielts_agent.modules.srs.models import CardGenerationRequest

learner_id = sys.argv[1]
settings = Settings.from_env()
store = PostgresSRSCardStore(os.environ["DATABASE_URL"])
tools = SRSTools(store, LLMClient(settings))

print("== 1. Thẻ đến hạn (chỉ đọc DB) ==")
due = tools.get_due_cards(learner_id)
print(json.dumps(due, ensure_ascii=False, default=str, indent=2)[:1500])

print("\n== 2. Lịch ôn ==")
print(json.dumps(tools.get_review_schedule(learner_id), ensure_ascii=False, default=str, indent=2)[:1000])

print("\n== 3. Sinh thẻ bằng LLM THẬT (sẽ ghi 2 thẻ vào DB) ==")
res = tools.generate_cards(CardGenerationRequest(
    learner_id=learner_id, skill="Writing",
    context="Learner confuses make/do collocations", num_cards=2))
print(json.dumps(res, ensure_ascii=False, default=str, indent=2))