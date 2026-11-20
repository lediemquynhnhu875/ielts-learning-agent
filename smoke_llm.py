import os
from dotenv import load_dotenv
load_dotenv(override=True)
import litellm

keys = [k.strip() for k in os.environ.get("OPENROUTER_API_KEY", "").split(",") if k.strip()]
print("số key:", len(keys))

for i, k in enumerate(keys):
    try:
        r = litellm.completion(
            model=os.environ["LLM_MODEL"],
            api_base=os.environ.get("LLM_API_BASE") or None,
            api_key=k,
            messages=[{"role": "user", "content": "Reply with exactly: OK"}],
            max_tokens=20,
        )
        print(i, "OK:", r.choices[0].message.content)
    except Exception as e:
        print(i, "LỖI:", type(e).__name__, str(e)[:120])