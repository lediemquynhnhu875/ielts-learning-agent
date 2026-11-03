#!/usr/bin/env python3
"""Thu nhanh tung model trong spec.yaml voi 1 yeu cau don gian (khong ton nhieu token).

  python check_model.py            # thu moi model trong llm.models
Neu model tra ve rong + finish_reason=length du chi doi in {"ok":1} -> model suy luan an ngan sach, nen doi model
(hoac dat llm.extra_body.reasoning). Dung 1 key dau tien trong danh sach."""
import json
import os
import sys

import requests

from common import load_spec

spec = load_spec(sys.argv[1] if len(sys.argv) > 1 else "spec.yaml")
llm = spec["llm"]
keys = [k.strip() for k in os.environ.get(llm["api_key_env"], "").split(",") if k.strip()]
if not keys:
    sys.exit(f"Thieu bien moi truong {llm['api_key_env']}")
models = sorted({m for v in llm["models"].values() for m in v})
for m in models:
    body = {"model": m, "max_tokens": 300, "temperature": 0,
            "messages": [{"role": "user", "content": 'Return exactly this JSON and nothing else: {"ok": 1}'}]}
    body.update(llm.get("extra_body") or {})
    try:
        r = requests.post(llm["base_url"].rstrip("/") + "/chat/completions", timeout=llm["timeout_s"],
                          headers={"Authorization": f"Bearer {keys[0]}", **llm.get("extra_headers", {})}, json=body)
        if r.status_code != 200:
            print(f"{m}: HTTP {r.status_code} {r.text[:150]}")
            continue
        j = r.json()
        ch = j["choices"][0]
        rt = ((j.get("usage") or {}).get("completion_tokens_details") or {}).get("reasoning_tokens")
        content = (ch.get("message") or {}).get("content")
        verdict = "OK" if content and content.strip() else "RONG -> khong dung duoc (hoac can tat reasoning)"
        print(f"{m}: {verdict} | finish={ch.get('finish_reason')} reasoning_tokens={rt} | content={str(content)[:60]!r}")
    except Exception as ex:
        print(f"{m}: loi {type(ex).__name__}: {ex}")
