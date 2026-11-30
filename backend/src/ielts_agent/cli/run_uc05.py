import os, sys
from dotenv import load_dotenv
load_dotenv(override=True)

from ielts_agent.infrastructure.llm.config import Settings
from ielts_agent.modules.study_planner.db.repositories import PostgresStudyPlannerRepository
from ielts_agent.modules.study_planner.agent import StudyPlannerAgent

learner_id = sys.argv[1]
settings = Settings.from_env()
repo = PostgresStudyPlannerRepository(os.environ["DATABASE_URL"])
agent = StudyPlannerAgent(settings, repo)

plan = agent.plan_for_learner(learner_id)   # gọi LLM thật
print("version:", plan.version, "| status:", plan.status)
print("rationale:", plan.rationale)
for it in plan.items:
    print("-", it)