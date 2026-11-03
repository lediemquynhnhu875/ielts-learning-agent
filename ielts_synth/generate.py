#!/usr/bin/env python3
"""Sinh dap an Writing / Speaking bang LLM (OpenAI-compatible: OpenRouter, Groq, ...).

  python generate.py --stage pilot --show-prompt      # xem prompt + uoc luong token, KHONG goi API
  python generate.py --stage pilot --mock             # chay thu toan bo luong bang du lieu gia
  python generate.py --stage pilot                    # chay that (can API key + dien model trong spec.yaml)

Dac diem: job_id xac dinh -> chay lai bo qua job da ok (resume); luu raw moi lan goi;
validator (W1, W5, snippet, adherence) -> gui lai kem loi toi da max_attempts; fallback model.
Dau ra: data/raw/<job_id>.json, data/gen_jobs.jsonl, data/answers_<stage>.jsonl
"""
import argparse
import collections
import hashlib
import json
import os
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from common import (MARKDOWN_RE, META_RE, STAGE_DIR_RE, VIET_RE, count_words, load_hints, load_spec,
                    load_taxonomy, p, profile, read_json, read_jsonl, render, write_json, write_jsonl)

LOCK = threading.Lock()
STATE = {"no_json_mode": False}


# ======================================================================= prompt building
def read_prompt(spec, name):
    return p(f"{spec['paths']['prompts_dir']}/{name}").read_text(encoding="utf-8")


def render_data(d):
    L = []
    if "series" in d:
        L.append(f"{d.get('x_label', '')}: " + ", ".join(map(str, d["x"])))
        L += [f"- {s['name']}: " + ", ".join(map(str, s["values"])) for s in d["series"]]
    for ch in d.get("charts", []):                       # pie
        L.append(f"Pie chart {ch['label']}: " + "; ".join(f"{s['name']} {s['value']}" for s in ch["slices"]))
    for st in d.get("stages", []):                       # process
        L.append(f"{st['step']}. {st['text']}")
    for m in d.get("maps", []):                          # map
        L.append(f"Map {m['label']}:")
        for f in m["features"]:
            det = f"; {f['detail']}" if f.get("detail") else ""
            L.append(f"- {f['name']} ({f['location']}{det})")
    for c in d.get("components", []):                    # mixed
        L.append(f"[{c.get('chart_type', '')}] {c.get('title', '')} ({c.get('units', '')})")
        L += render_data(c)
    return L


def render_task(task):
    if task["task_type"] == "task2":
        return f"{task['statement']}\n{task['instruction']}"
    L = [task["instruction"], f"Title: {task.get('title', '')}; units: {task.get('units', '')}"]
    return "\n".join(L + render_data(task["data"]))


def plan_block(plan, hints, inline):
    L = []
    for c, n in plan["language"].items():
        line = f"- {c} x{n} [SPAN]"
        if inline:
            line += f": {hints[c]['instruction']} E.g. {hints[c]['example']}"
        L.append(line)
    for c in plan["flags"]:
        line = f"- {c} x1 [FLAG]"
        if inline:
            line += f": {hints[c]['instruction']}"
        L.append(line)
    return "\n".join(L) or "- (no deliberate errors: write accurately)"


def reference_block(spec, skill, hints):
    """Che do cached_prefix: toan bo ma loi + bang profile nam trong system prompt (co dinh -> cache duoc)."""
    prefix = "WRI" if skill == "writing" else "SPE"
    L = ["", "ERROR CODES (SPAN = copy the exact erroneous words; FLAG = structural, snippet empty)"]
    for c, h in hints.items():
        if c.startswith(prefix + "."):
            ex = f" E.g. {h['example']}" if h["example"] else ""
            L.append(f"- {c} [{h['kind'].upper()}]: {h['instruction']}{ex}")
    L += ["", "LEVEL PROFILES (the user message names the one to use)"]
    for pr in spec[skill]["band_profiles"]:
        extra = f"; fluency: {pr['fluency']}" if "fluency" in pr else f"; coherence: {pr['coherence']}"
        L.append(f"- Level {pr['band']}: structure: {pr['structure']}; vocabulary: {pr['vocab']}{extra}")
    return "\n".join(L)


def profile_block(spec, skill, band, inline):
    if not inline:
        return f"LEVEL PROFILE: use the profile for level {band} from the system prompt."
    pr = profile(spec[skill]["band_profiles"], band)
    third = f"fluency: {pr['fluency']}" if skill == "speaking" else f"coherence/task: {pr['coherence']}"
    return f"LEVEL PROFILE: structure: {pr['structure']}; vocabulary: {pr['vocab']}; {third}."


def build_prompts(spec, hints, cell, wprompts):
    skill, inline = cell["skill"], spec["llm"]["taxonomy_mode"] == "inline_subset"
    ref = "" if inline else reference_block(spec, skill, hints)
    system = render(read_prompt(spec, f"{skill}_system.txt"), reference_block=ref).rstrip() + "\n"
    per, plan = cell["persona"], cell["plan"]
    common = dict(age=per["age"], years=per["years_english"],
                  profile_block=profile_block(spec, skill, cell["intended_band"], inline),
                  plan_block=plan_block(plan, hints, inline))
    tpl = read_prompt(spec, f"{skill}_user.txt")
    if skill == "writing":
        task = wprompts[cell["task_id"]]
        user = render(tpl, task_type=cell["task_type"].replace("task", "Task "), task_text=render_task(task),
                      target_words=cell["target_words"], min_words=cell["min_words"], **common)
    else:
        wr = cell["word_ranges"]
        qb = "\n".join(f"[{q['id']}] " + ("(Part 2 cue card) " if q["part"] == 2 else f"(Part {q['part']}) ") + q["text"]
                       for q in cell["questions"])
        user = render(tpl, p1=f"{wr['p1'][0]}-{wr['p1'][1]}", p2_target=cell["p2_target"],
                      p3=f"{wr['p3'][0]}-{wr['p3'][1]}", questions_block=qb, **common)
    return system, user.rstrip() + "\n"


# ======================================================================= LLM call
def parse_json(s):
    if not isinstance(s, str) or not s.strip():
        raise ValueError("empty response")
    s = re.sub(r"^```(?:json)?|```$", "", s.strip(), flags=re.M).strip()
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        raise ValueError("no JSON object found")
    return json.loads(s[i:j + 1])


class ModelLimited(RuntimeError):
    """Model bi gioi han chung (nhieu key cung 429) -> bo model nay, sang model ke tiep."""


class KeyPool:
    """Xoay vong nhieu API key (round-robin). Key bi gioi han -> cooldown; key sai/het tien -> loai han."""

    def __init__(self, raw, cooldown_s, max_wait_s=900):
        self.keys = [k.strip() for k in raw.split(",") if k.strip()]
        self.cooldown_s = cooldown_s
        self.max_wait_s = max_wait_s
        self.streak = 0                      # so lan 429 lien tiep (reset khi co 1 request thanh cong)
        self.until = [0.0] * len(self.keys)
        self.dead = set()
        self.i = 0
        self.lock = threading.Lock()

    @staticmethod
    def tag(key):
        return "..." + key[-4:]

    def get(self):
        """Tra ve (index, key) kha dung ke tiep; neu tat ca dang cooldown thi cho key som het han nhat."""
        while True:
            with self.lock:
                alive = [j for j in range(len(self.keys)) if j not in self.dead]
                if not alive:
                    raise RuntimeError("Tat ca API key deu bi loai (401/403/het tien). Kiem tra danh sach key.")
                now = time.time()
                for off in range(len(self.keys)):
                    j = (self.i + off) % len(self.keys)
                    if j not in self.dead and self.until[j] <= now:
                        self.i = (j + 1) % len(self.keys)
                        return j, self.keys[j]
                wait = min(self.until[j] for j in alive) - now
                if wait > self.max_wait_s:
                    raise RuntimeError(
                        f"Tat ca key bi gioi han, key som nhat con ~{wait / 60:.0f} phut. Nhieu kha nang het quota ngay "
                        "hoac gioi han o muc model/tai khoan. Doi model, doi provider hoac cho den khi reset.")
            time.sleep(max(0.2, min(wait, 30)))

    def cooldown(self, j, secs):
        with self.lock:
            self.until[j] = max(self.until[j], time.time() + secs)

    def reset(self):
        with self.lock:
            self.streak = 0
            self.until = [0.0] * len(self.keys)      # cooldown do gioi han cua model khong ap dung cho model khac

    def hit(self):
        with self.lock:
            self.streak += 1
            return self.streak

    def ok(self):
        with self.lock:
            self.streak = 0

    def kill(self, j):
        with self.lock:
            self.dead.add(j)


def throttle(interval):
    """Gian cach toi thieu giua 2 request (ca khi nhieu luong) - hop voi model free ~20 req/phut."""
    if not interval:
        return
    with LOCK:
        now = time.time()
        wait = STATE.get("next_ok", 0) - now
        STATE["next_ok"] = max(now, STATE.get("next_ok", 0)) + interval
    if wait > 0:
        time.sleep(wait)


def reset_seconds(r, default):
    """Doc thoi gian cho tu Retry-After hoac X-RateLimit-Reset (OpenRouter: epoch mili-giay)."""
    if r is None:
        return default
    ra = r.headers.get("Retry-After", "")
    if ra.replace(".", "", 1).isdigit():
        return float(ra)
    rs = r.headers.get("X-RateLimit-Reset", "")
    if rs.replace(".", "", 1).isdigit():
        v = float(rs)
        return max(1.0, v / 1000 - time.time()) if v > 1e11 else max(1.0, v - time.time() if v > 1e9 else v)
    return default


def get_pool(spec):
    with LOCK:
        if "pool" not in STATE:
            raw = os.environ.get(spec["llm"]["api_key_env"], "")
            STATE["pool"] = KeyPool(raw, spec["llm"].get("key_cooldown_s", 60), spec["llm"].get("max_wait_s", 900))
        return STATE["pool"]


def call_llm(spec, model, messages):
    llm, pool = spec["llm"], get_pool(spec)
    rate_codes = set(llm.get("rate_limit_statuses", [419, 429]))
    body = {"model": model, "messages": messages, "temperature": llm["temperature"],
            "top_p": llm["top_p"], "max_tokens": llm["max_tokens"]}
    if llm.get("json_mode") and not STATE["no_json_mode"]:
        body["response_format"] = {"type": "json_object"}
    body.update(llm.get("extra_body") or {})                   # vd {"reasoning": {"effort": "low"}} (OpenRouter)
    url = llm["base_url"].rstrip("/") + "/chat/completions"
    tries = max(llm["max_http_retries"], 2 * len(pool.keys))
    empties = 0
    for k in range(tries):
        throttle(llm.get("min_interval_s", 0))
        j, key = pool.get()
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json", **llm.get("extra_headers", {})}
        try:
            r = requests.post(url, headers=headers, json=body, timeout=llm["timeout_s"])
            status, jj = r.status_code, None
            if status == 200:
                jj = r.json()
                err = jj.get("error") if isinstance(jj, dict) else None
                if err or "choices" not in jj:                # mot so provider tra 200 kem body loi
                    code = err.get("code") if isinstance(err, dict) else None
                    status = int(code) if isinstance(code, int) else 503
        except (requests.RequestException, ValueError) as ex:
            status, r = 599, None                              # loi mang/timeout -> xu ly nhu 5xx
            print(f"  [key {pool.tag(key)}] network error: {str(ex)[:80]}", file=sys.stderr)
        if status == 200:
            pool.ok()
            ch = jj["choices"][0]
            content = (ch.get("message") or {}).get("content")
            if not isinstance(content, str) or not content.strip():     # response rong (content null)
                empties += 1
                reason = ch.get("finish_reason") or ch.get("native_finish_reason")
                ud = jj.get("usage") or {}
                rt = (ud.get("completion_tokens_details") or {}).get("reasoning_tokens")
                hint = f", reasoning_tokens={rt}" if rt is not None else ""
                cap = llm.get("max_tokens_cap", 8000)
                if reason == "length" and body["max_tokens"] < cap:   # het token (thuong do model 'nghi' an) -> tang gap doi
                    body["max_tokens"] = min(cap, body["max_tokens"] * 2)
                    hint += f" -> tang max_tokens len {body['max_tokens']}"
                print(f"  [key {pool.tag(key)}] response rong (finish_reason={reason}{hint}), lan {empties}", file=sys.stderr)
                if empties >= 3:
                    raise RuntimeError(f"{model} tra ve noi dung rong {empties} lan (finish_reason={reason}). "
                                       "Co the la model suy luan: dat llm.extra_body.reasoning hoac doi model.")
                continue
            u = jj.get("usage") or {}
            cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens", 0) or 0
            return content, {
                "tokens_in": u.get("prompt_tokens", 0), "tokens_out": u.get("completion_tokens", 0), "cached": cached}
        if status == 400 and "response_format" in body:
            body.pop("response_format")
            STATE["no_json_mode"] = True                       # provider khong ho tro json_mode -> tat
            continue
        if status in (401, 403, 402):                          # key sai / het tien -> loai han
            pool.kill(j)
            print(f"  [key {pool.tag(key)}] HTTP {status}: loai key", file=sys.stderr)
            continue
        if status in rate_codes:                               # gioi han -> cooldown, doi key
            secs = reset_seconds(r, llm.get("key_cooldown_s", 60))
            pool.cooldown(j, secs)
            streak = pool.hit()
            msg = (r.text or "")[:160].replace("\n", " ") if r is not None else ""
            print(f"  [key {pool.tag(key)}] HTTP {status}: cooldown {secs:.0f}s | {msg}", file=sys.stderr)
            if streak >= llm.get("give_up_streak", 4):          # nghen dai dang -> bo model nay
                pool.reset()
                raise ModelLimited(f"{model}: {streak} lan 429 lien tiep tren nhieu key (gioi han chung)")
            if streak >= llm.get("global_backoff_after", 3):    # nhieu key lien tiep deu 429 -> gioi han chung
                pause = min(llm.get("global_backoff_max_s", 300),
                            llm.get("global_backoff_s", 15) * 2 ** min(streak - llm.get("global_backoff_after", 3), 6))
                print(f"  {streak} lan 429 lien tiep -> nghi {pause:.0f}s (kha nang gioi han chung, khong phai theo key)",
                      file=sys.stderr)
                time.sleep(pause)
            continue
        if status >= 500:                                      # loi server: cooldown ngan + backoff nhe
            pool.cooldown(j, 5)
            print(f"  [key {pool.tag(key)}] HTTP {status}: doi key", file=sys.stderr)
            time.sleep(min(30, 2 ** min(k, 5) * 0.5 + random.random()))
            continue
        r.raise_for_status()                                   # 4xx khac: bao loi that
    raise RuntimeError("LLM call failed after retries / all keys limited")


def system_message(spec, text):
    if spec["llm"].get("cache_control"):
        return {"role": "system", "content": [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]}
    return {"role": "system", "content": text}


# ======================================================================= mock (chay thu khong can API)
def mock_call(cell, hints):
    filler = "People often talk about this topic because it matters in daily life."
    k = 0
    if cell["skill"] == "writing":
        sents, errs = [], []
        for c, n in cell["plan"]["language"].items():
            for _ in range(n):
                k += 1
                snip = f"mockerror{k} here"
                sents.append(f"The idea is clear and {snip} in this answer.")
                errs.append({"code": c, "snippet": snip})
        errs += [{"code": c, "snippet": ""} for c in cell["plan"]["flags"]]
        while count_words(" ".join(sents)) < cell["target_words"]:
            sents.append(filler)
        third = max(1, len(sents) // 3)
        text = "\n\n".join(" ".join(sents[i:i + third]) for i in range(0, len(sents), third))
        return json.dumps({"text": text, "errors": errs}), {"tokens_in": 0, "tokens_out": 0, "cached": 0}
    answers, wr = [], cell["word_ranges"]
    for q in cell["questions"]:
        n = cell["p2_target"] if q["part"] == 2 else sum(wr[f"p{q['part']}"]) // 2
        answers.append({"id": q["id"], "text": " ".join((filler.split() * (n // 10 + 1))[:n])})
    errs = []
    for c, n in cell["plan"]["language"].items():
        for _ in range(n):
            k += 1
            a = answers[k % len(answers)]
            a["text"] += f" mockerror{k}"
            errs.append({"id": a["id"], "code": c, "snippet": f"mockerror{k}"})
    errs += [{"id": answers[0]["id"], "code": c, "snippet": ""} for c in cell["plan"]["flags"]]
    return json.dumps({"answers": answers, "errors": errs}), {"tokens_in": 0, "tokens_out": 0, "cached": 0}


# ======================================================================= validation
def check_errors(errs, texts, plan, hints, spec):
    """texts: dict key -> van ban de doi chieu snippet (Writing key=None; Speaking key=answer id)."""
    msgs, valid, bad, span_total = [], collections.Counter(), 0, 0
    for e in errs if isinstance(errs, list) else []:
        c = e.get("code")
        if c not in hints:
            msgs.append(f"unknown error code {c!r}; use only the planned codes")
            continue
        if hints[c]["kind"] == "span":
            span_total += 1
            key = e.get("id") if len(texts) > 1 or None not in texts else None
            sn = e.get("snippet", "")
            if not sn or key not in texts or sn not in texts[key]:
                bad += 1
                continue
        valid[c] += 1
    if span_total and bad / span_total > spec["validation"]["max_bad_snippet_rate"]:
        msgs.append(f"{bad} of {span_total} SPAN snippets are not exact substrings of the text; copy them verbatim")
    planned = dict(plan["language"])
    total = sum(planned.values()) + len(plan["flags"])
    hit = sum(min(valid[c], n) for c, n in planned.items()) + sum(1 for c in plan["flags"] if valid[c] > 0)
    adherence = hit / total if total else 1.0
    if adherence < spec["validation"]["min_adherence"]:
        miss = [f"{c} x{n} (found {valid[c]})" for c, n in planned.items() if valid[c] < n]
        msgs.append("planned errors missing: " + ", ".join(miss) + "; insert them and list them in 'errors'")
    return msgs, {"adherence": round(adherence, 3), "bad_snippets": bad, "span_reported": span_total}


def text_rules(t, speaking=False):
    m = []
    if MARKDOWN_RE.search(t):
        m.append("contains markdown/bullets")
    if speaking and STAGE_DIR_RE.search(t):
        m.append("contains brackets or stage directions")
    if META_RE.search(t):
        m.append("mentions band/IELTS/AI/simulation/plan")
    if VIET_RE.search(t):
        m.append("contains Vietnamese characters")
    return m


def validate_writing(spec, hints, cell, data):
    errs, text = [], data.get("text")
    if not isinstance(text, str) or not text.strip():
        return ["field 'text' missing or empty"], {}
    wc = count_words(text)
    if wc < cell["min_words"]:
        errs.append(f"text has {wc} words, minimum is {cell['min_words']}; write longer (target {cell['target_words']})")
    if wc > cell["target_words"] * 1.45:
        errs.append(f"text has {wc} words, far above target {cell['target_words']}; shorten")
    errs += [f"text {m}" for m in text_rules(text)]
    m2, metrics = check_errors(data.get("errors"), {None: text}, cell["plan"], hints, spec)
    metrics["words"] = wc
    return errs + m2, metrics


def validate_speaking(spec, hints, cell, data):
    ans = data.get("answers")
    if not isinstance(ans, list):
        return ["field 'answers' missing"], {}
    ids, want = [a.get("id") for a in ans], [q["id"] for q in cell["questions"]]
    if ids != want:
        return [f"answers must have exactly these ids in order: {want}; got {ids}"], {}
    errs, texts, words = [], {}, collections.defaultdict(list)
    part = {q["id"]: q["part"] for q in cell["questions"]}
    for a in ans:
        t = a.get("text", "")
        texts[a["id"]] = t
        words[part[a["id"]]].append(count_words(t))
        errs += [f"answer {a['id']} {m}" for m in text_rules(t, speaking=True)]
    wr = cell["word_ranges"]
    for pt in (1, 3):
        avg = sum(words[pt]) / len(words[pt])
        lo, hi = wr[f"p{pt}"]
        if not (lo * 0.6 <= avg <= hi * 1.5):
            errs.append(f"Part {pt} average answer length is {avg:.0f} words; target {lo}-{hi}")
    lo, hi = wr["p2"]
    if not (lo * 0.7 <= words[2][0] <= hi * 1.4):
        errs.append(f"Part 2 has {words[2][0]} words; target about {cell['p2_target']}")
    m2, metrics = check_errors(data.get("errors"), texts, cell["plan"], hints, spec)
    metrics["words"] = {f"p{k}": sum(v) for k, v in words.items()}
    return errs[:8] + m2, metrics


# ======================================================================= job runner
def job_id_for(spec, cell):
    pv = spec["prompt_versions"][cell["skill"]]
    return hashlib.sha1(json.dumps({"pv": pv, "cell": cell}, sort_keys=True).encode()).hexdigest()[:16]


def log_job(spec, row):
    with LOCK:
        fp = p(f"{spec['paths']['out_dir']}/gen_jobs.jsonl")
        fp.parent.mkdir(parents=True, exist_ok=True)
        with fp.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def run_cell(spec, hints, wprompts, cell, mock, force):
    out = spec["paths"]["out_dir"]
    jid = job_id_for(spec, cell)
    rawp = p(f"{out}/raw/{jid}.json")
    if rawp.exists() and not force and read_json(rawp)["status"] == "ok":
        return {"cell_id": cell["cell_id"], "job_id": jid, "status": "skipped"}
    system, user = build_prompts(spec, hints, cell, wprompts)
    models = ["mock"] if mock else spec["llm"]["models"][cell["skill"]]
    skip = STATE.setdefault("skip_until", {})
    live = [m for m in models if skip.get(m, 0) <= time.time()]
    models = live or models                                    # tat ca deu dang bi bo qua -> thu lai tat ca
    validate = validate_writing if cell["skill"] == "writing" else validate_speaking
    llm, calls, total, u = spec["llm"], 0, collections.Counter(), {}
    for model in models:
        limited = False
        base = [system_message(spec, system), {"role": "user", "content": user}]
        msgs = list(base)
        for attempt in range(1, llm["max_attempts"] + 1):
            data, raw, errs, metrics = None, "", [], {}
            for rr in range(llm["repair_rounds"] + 1):
                t0 = time.time()
                try:
                    raw, u = mock_call(cell, hints) if mock else call_llm(spec, model, msgs)
                except ModelLimited as ex:                    # gioi han chung -> sang model ke, nho 5 phut
                    limited = True
                    skip[model] = time.time() + llm.get("model_skip_s", 300)
                    errs = [f"API error: {ex}"]
                    print(f"  >> bo model {model} (gioi han chung), thu model ke tiep", file=sys.stderr)
                    log_job(spec, {"job_id": jid, "cell_id": cell["cell_id"], "model": model, "attempt": attempt,
                                   "status": "model_limited", "error": str(ex)[:300]})
                    break
                except Exception as ex:                       # loi mang/HTTP: ghi lai, thu model/attempt ke
                    errs = [f"API error: {ex}"]
                    log_job(spec, {"job_id": jid, "cell_id": cell["cell_id"], "model": model, "attempt": attempt,
                                   "status": "api_error", "error": str(ex)[:300]})
                    break
                calls += 1
                total.update(u)
                try:
                    data = parse_json(raw)
                    break
                except ValueError as ex:
                    errs = [f"invalid JSON ({ex})"]
                    msgs = msgs + [{"role": "assistant", "content": raw},
                                   {"role": "user", "content": "That was not valid JSON. Return only the corrected JSON object."}]
            if limited:
                break
            if data is not None:
                errs, metrics = validate(spec, hints, cell, data)
            status = "ok" if data is not None and not errs else "invalid"
            log_job(spec, {"job_id": jid, "cell_id": cell["cell_id"], "model": model, "attempt": attempt,
                           "status": status, "errors": errs[:5], "metrics": metrics,
                           "latency_s": round(time.time() - t0, 2), **u})
            if status == "ok":
                rec = {"job_id": jid, "cell_id": cell["cell_id"], "status": "ok", "model": model,
                       "prompt_version": spec["prompt_versions"][cell["skill"]], "taxonomy_mode": llm["taxonomy_mode"],
                       "attempts": attempt, "calls": calls, "usage": dict(total), "metrics": metrics, "data": data}
                write_json(rawp, rec)
                return {"cell_id": cell["cell_id"], "job_id": jid, "status": "ok", "model": model,
                        "attempts": attempt, "metrics": metrics, "usage": dict(total)}
            if data is not None:
                msgs = base + [{"role": "assistant", "content": raw},
                               {"role": "user", "content": "Fix these problems and return the full JSON object again:\n- " + "\n- ".join(errs)}]
    write_json(rawp, {"job_id": jid, "cell_id": cell["cell_id"], "status": "failed", "last_errors": errs, "last_raw": raw})
    return {"cell_id": cell["cell_id"], "job_id": jid, "status": "failed", "errors": errs}


def safe_run(spec, hints, wprompts, cell, mock, force):
    """Loi bat ngo o 1 cell khong lam sap ca lan chay: ghi lai va chay tiep cell sau."""
    try:
        return run_cell(spec, hints, wprompts, cell, mock, force)
    except Exception as ex:
        print(f"  !! {cell['cell_id']}: loi bat ngo {type(ex).__name__}: {ex}", file=sys.stderr)
        log_job(spec, {"cell_id": cell["cell_id"], "status": "crashed", "error": f"{type(ex).__name__}: {str(ex)[:300]}"})
        return {"cell_id": cell["cell_id"], "job_id": "-", "status": "failed", "errors": [f"{type(ex).__name__}: {ex}"]}


def collect(spec, stage, cells):
    rows = []
    for c in cells:
        rawp = p(f"{spec['paths']['out_dir']}/raw/{job_id_for(spec, c)}.json")
        if not rawp.exists():
            continue
        r = read_json(rawp)
        if r["status"] != "ok":
            continue
        d = r["data"]
        rows.append({"cell_id": c["cell_id"], "skill": c["skill"], "job_id": r["job_id"], "model": r["model"],
                     "prompt_version": r["prompt_version"], "metrics": r["metrics"], "errors": d.get("errors", []),
                     **({"text": d["text"]} if c["skill"] == "writing" else {"answers": d["answers"]})})
    write_jsonl(f"{spec['paths']['out_dir']}/answers_{stage}.jsonl", rows)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["pilot", "full"], default="pilot")
    ap.add_argument("--skill", choices=["writing", "speaking", "all"], default="all")
    ap.add_argument("--only", nargs="*", help="chi chay cac cell_id nay")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--show-prompt", action="store_true")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--spec", default="spec.yaml")
    a = ap.parse_args()

    spec = load_spec(a.spec)
    hints = load_hints(spec["paths"]["error_hints"], load_taxonomy(spec["paths"]["taxonomy"]))
    wp = read_json(spec["paths"]["writing_prompts"])
    wprompts = {t["task_id"]: t for t in wp["task1"] + wp["task2"]}
    cells = [c for c in read_json(f"{spec['paths']['out_dir']}/grid_{a.stage}.json")
             if a.skill in ("all", c["skill"]) and (not a.only or c["cell_id"] in a.only)]
    if a.limit:
        cells = cells[:a.limit]

    if a.show_prompt:
        seen = set()
        for c in cells:
            if c["skill"] in seen:
                continue
            seen.add(c["skill"])
            s, u = build_prompts(spec, hints, c, wprompts)
            print(f"===== {c['cell_id']} | mode={spec['llm']['taxonomy_mode']}\n--- SYSTEM (~{len(s)//4} tokens, co dinh)\n{s}"
                  f"--- USER (~{len(u)//4} tokens, doi theo cell)\n{u}")
        return
    if not a.mock:
        bad = [m for sk in ("writing", "speaking") for m in spec["llm"]["models"][sk] if "REPLACE" in m]
        if bad:
            sys.exit("Chua dien model that trong spec.yaml (llm.models). Dung --mock de chay thu.")
        n_keys = len(get_pool(spec).keys)
        if not n_keys:
            sys.exit(f"Thieu bien moi truong {spec['llm']['api_key_env']} (nhieu key: cach nhau bang dau phay)")
        print(f"API keys: {n_keys} (xoay vong khi 429/419/5xx)")

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        for r in ex.map(lambda c: safe_run(spec, hints, wprompts, c, a.mock, a.force), cells):
            u = r.get("usage", {})
            print(f"{r['cell_id']:9s} {r['status']:8s} {r.get('model', ''):24s} attempts={r.get('attempts', '-')} "
                  f"adherence={r.get('metrics', {}).get('adherence', '-')} in={u.get('tokens_in', 0)} "
                  f"cached={u.get('cached', 0)} out={u.get('tokens_out', 0)}" + (f"  ERR: {r['errors'][:2]}" if r["status"] == "failed" else ""))
    rows = collect(spec, a.stage, read_json(f"{spec['paths']['out_dir']}/grid_{a.stage}.json"))
    print(f"-> {len(rows)} dap an ok -> {spec['paths']['out_dir']}/answers_{a.stage}.jsonl")


if __name__ == "__main__":
    main()
