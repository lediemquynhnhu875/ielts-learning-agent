import os, sys, json
from dotenv import load_dotenv
load_dotenv(override=True)

from app.core.config import Settings
from app.db.repositories import PostgresSRSCardStore
from app.agents.uc06_srs.agent import SRSAgent

learner_id = sys.argv[1]
agent = SRSAgent(Settings.from_env(), PostgresSRSCardStore(os.environ["DATABASE_URL"]))

# Không truyền review_qualities: chỉ mở phiên + xem lịch (không ghi DB)
out = agent.run_session(learner_id)
print(json.dumps(out, ensure_ascii=False, default=str, indent=2)[:3000])