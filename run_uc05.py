import os, sys
from dotenv import load_dotenv
load_dotenv(override=True)

from app.core.config import Settings
from app.db.repositories import PostgresStudyPlannerRepository
from app.agents.uc05_study_planner.agent import StudyPlannerAgent

learner_id = sys.argv[1]
settings = Settings.from_env()
repo = PostgresStudyPlannerRepository(os.environ["DATABASE_URL"])
agent = StudyPlannerAgent(settings, repo)

plan = agent.plan_for_learner(learner_id)   # gọi LLM thật
print("version:", plan.version, "| status:", plan.status)
print("rationale:", plan.rationale)
for it in plan.items:
    print("-", it)