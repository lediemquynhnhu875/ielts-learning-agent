#!/usr/bin/env python3
"""Sinh dap an Writing / Speaking bang LLM (OpenAI-compatible: OpenRouter, Groq, ...).

  python generate.py --stage pilot --show-prompt      # xem prompt + uoc luong token, KHONG goi API
  python generate.py --stage pilot --mock             # chay thu toan bo luong bang du lieu gia
  python generate.py --stage pilot                    # chay that bang Transformers (GPU, khong can API key/server)

Dac diem: job_id xac dinh -> chay lai bo qua job da ok (resume); luu raw moi lan goi;
validator (W1, W5, snippet, adherence) -> gui lai kem loi toi da max_attempts; fallback model.
Dau ra: data/raw/<job_id>.json, data/gen_jobs.jsonl, data/answers_<stage>.jsonl
"""
import argparse
import collections
import copy
import hashlib
from transformers import BitsAndBytesConfig
import json
import os
from pathlib import Path
import random
import re
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

import inject_errors                                   # Buoc B: chen loi bang quy tac

from common import (MARKDOWN_RE, META_RE, STAGE_DIR_RE, VIET_RE, count_words, load_hints, load_spec,
                    load_taxonomy, p, profile, read_json, read_jsonl, render, write_json, write_jsonl)

LOCK = threading.Lock()
# Model/tokenizer duoc nap lazy mot lan cho moi model; generation duoc khoa de an toan GPU.
MODEL_LOCK = threading.Lock()
MODEL_CACHE = {}
STATE = {}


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


DEFAULT_STYLE = [   # band, sent=[avg words/sentence lo,hi], max_sent, long=ti le tu >=9 chu cai toi da, max_par=so doan toi da
    {"band": 4.0, "sent": [8, 16],  "max_sent": 23, "long": 0.13, "max_par": 4},
    {"band": 4.5, "sent": [8, 13],  "max_sent": 24, "long": 0.10, "max_par": 4},
    {"band": 5.0, "sent": [9, 15],  "max_sent": 26, "long": 0.12, "max_par": 5},
    {"band": 5.5, "sent": [11, 17], "max_sent": 30, "long": 0.13, "max_par": 5},
    {"band": 6.0, "sent": [13, 18], "max_sent": 32, "long": 0.14, "max_par": 5},
    {"band": 6.5, "sent": [14, 20], "max_sent": 36, "long": 0.16, "max_par": 5},
    {"band": 7.0, "sent": [15, 22], "max_sent": 40, "long": 0.18, "max_par": 5},
    {"band": 7.5, "sent": [16, 24], "max_sent": 44, "long": 0.20, "max_par": 6},
    {"band": 8.0, "sent": [17, 26], "max_sent": 48, "long": 0.22, "max_par": 6},
]
_WORD = re.compile(r"[A-Za-z']+")
_SUFFIX = re.compile(r"(ations|ation|ions|ion|ings|ing|ied|ies|ed|es|ly|s|e|y)$")


def stem(w):
    """Stem tho de 'generated/generating/generation', 'country/countries' cung mot goc."""
    w = w.lower()
    s = re.sub(r"at$", "", _SUFFIX.sub("", w))
    return s if len(s) >= 4 else w


META_PHRASES = ["sentence length", "word count", "revised version", "simplified version", "shortened version",
                "short version", "here is your", "here's your", "as requested", "this version", "specified sentence",
                "keeping sentences short", "using simple words", "simple words", "common language"]


def style_limits(spec, cell):
    """Gioi han phong cach theo band; co chinh rieng cho Task 2 (de ngan, 7B viet cau dai) va Task 1 band cao."""
    table = spec.get("writing", {}).get("style_limits") or DEFAULT_STYLE
    lim = dict(min(table, key=lambda r: abs(r["band"] - cell["intended_band"])))
    b = cell["intended_band"]
    if cell.get("task_type") == "task2":
        lim["long"] = round(lim["long"] + 0.06, 3)           # de Task 2 ngan, it tu topic de loai
        if b <= 5.5:                                          # 7B viet Task 2 cau dai: TB 19-21, toi da 32-42
            lim["sent"] = [lim["sent"][0], lim["sent"][1] + 4]
            lim["max_sent"] = lim["max_sent"] + 10
    if cell.get("task_type") == "task1" and b >= 7.5:
        lim["sent"] = [lim["sent"][0] - 3, lim["sent"][1]]   # 7B ra 12-14 tu/cau o Task 1 band cao
    return lim


def style_stats(text, topic=frozenset()):
    sents = [x for x in re.split(r"(?<=[.!?])\s+", text.strip()) if x.strip()]
    lens = [len(_WORD.findall(x)) for x in sents] or [0]
    words = _WORD.findall(text)
    return {"avg_sent": round(sum(lens) / len(lens), 1), "max_sent": max(lens),
            "long_ratio": round(sum(1 for w in words if len(w) >= 9 and stem(w) not in topic) / max(1, len(words)), 3),
            "paragraphs": len([x for x in text.split("\n\n") if x.strip()])}


def style_check(spec, cell, text, topic=frozenset(), tol=None):
    """Kiem tra BAI SACH (truoc khi chen loi) co dung phong cach cua band khong. Tra ve (errs, metrics)."""
    lim, st = style_limits(spec, cell), style_stats(text, topic)
    lo, hi = lim["sent"]
    errs = []
    if tol is None:
        tol = float(spec.get("validation", {}).get("style_tolerance", 0.0))
    if st["avg_sent"] > hi * (1 + tol) or st["avg_sent"] < lo * (1 - tol):
        errs.append(f"average sentence length is {st['avg_sent']} words; required range is {lo}-{hi}")
    if st["max_sent"] > lim["max_sent"] * (1 + tol):
        errs.append(f"maximum sentence length is {st['max_sent']}; limit is {lim['max_sent']}")
    if st["long_ratio"] > lim["long"] * (1 + tol):
        errs.append(f"long-word ratio is {st['long_ratio']:.1%}; limit is {lim['long']:.1%}")
    if st["paragraphs"] > lim["max_par"]:
        errs.append(f"{st['paragraphs']} paragraphs; use at most {lim['max_par']}")
    low = text.lower()
    leak = [x for x in META_PHRASES if x in low]
    if leak:
        errs.append(f"the text talks about the writing instructions or the draft itself ({', '.join(leak[:3])}); "
                    "write only the learner's answer to the task")
    return errs, {"style": st}


STYLE_EXAMPLES = {   # (nhom band, loai bai) -> doan mau KHAC chu de; chi de bat chuoc do dai cau va muc tu vung
    ("low", "task2"): "Nowadays many people use phones to study. It is fast and easy. Students can find information in a few seconds. "
                      "But some students play games too much. They do not finish their homework. "
                      "I think phones are useful, but students must control their time.",
    ("low", "task1"): "The table shows how many tourists visited three cities. In 2015, Paris had the most visitors with 12 million. "
                      "Rome had 9 million and Madrid had 6 million. By 2020, all three cities had more visitors. "
                      "Madrid had the biggest rise. Overall, Paris stayed the most popular city.",
    ("mid", "task2"): "Many people think that cities are better places to live than villages. I agree with this idea for two main reasons. "
                      "First, cities have more jobs, so people can earn more money. Second, there are good schools and hospitals in cities, "
                      "which makes life easier for families. However, cities are also noisy and expensive. "
                      "In conclusion, I believe city life is better, although it has some problems.",
    ("mid", "task1"): "The table shows how many tourists visited three cities in 2015 and 2020. In 2015, Paris was the most popular city with "
                      "12 million visitors, followed by Rome with 9 million. Madrid had the lowest number, at 6 million. "
                      "By 2020, the number of visitors in all three cities had risen. The increase was biggest in Madrid. "
                      "Overall, Paris stayed the most visited city.",
}


def style_line(spec, cell):
    lim = style_limits(spec, cell)
    lo, hi = lim["sent"]
    return (f"STYLE LIMITS (hard limits, check them): average {lo}-{hi} words per sentence; no sentence longer than "
            f"{lim['max_sent']} words; at most {lim['max_par']} paragraphs; at most {int(round(lim['long'] * 100))}% long words "
            f"(9+ letters) - prefer simple everyday vocabulary.") + _example(cell)


def _example(cell):
    b = cell["intended_band"]
    if b > 5.5:
        return ""
    ex = STYLE_EXAMPLES[("low" if b <= 4.5 else "mid", cell["task_type"])]
    return ("\nSTYLE EXAMPLE (a different topic: copy ONLY its sentence length and simple word level, never its content):\n" + ex)


def two_step(spec):
    return bool(spec["llm"].get("two_step", True))


def cell_seed(cell, attempt=0):
    return int(hashlib.sha1(cell["cell_id"].encode()).hexdigest()[:8], 16) + attempt


def plan_block(plan, hints, inline, cell=None, spec=None):
    if spec is not None and two_step(spec):
        L = [f"- {c} [FLAG]" + (f": {hints[c]['instruction']}" if inline else "") for c in plan["flags"]]
        cues = inject_errors.cue_phrases(plan, random.Random(cell_seed(cell)), per_code=3, total=8)
        head = "\n".join(L) or "- (none)"
        if cues:
            head += ("\nUse several of these expressions NATURALLY and CORRECTLY somewhere in the text "
                     "(do not list them): " + "; ".join(cues))
        if cell is not None and cell["skill"] == "writing":
            head += "\n" + style_line(spec, cell)
        return head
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
    ts = two_step(spec)
    L = ["", "STRUCTURAL WEAKNESSES TO REPRODUCE (apply them in the way the user message lists)" if ts
         else "ERROR CODES (SPAN = copy the exact erroneous words; FLAG = structural, snippet empty)"]
    for c, h in hints.items():
        if ts and h["kind"] != "flag":
            continue
        if c.startswith(prefix + "."):
            ex = f" E.g. {h['example']}" if h["example"] else ""
            L.append(f"- {c} [{h['kind'].upper()}]: {h['instruction']}{ex}")
    L += ["", "LEVEL PROFILES (the user message names the one to use)"]
    for pr in spec[skill]["band_profiles"]:
        extra = f"; fluency: {pr['fluency']}" if "fluency" in pr else f"; coherence: {pr['coherence']}"
        if skill == "writing" and pr.get("task_achievement"):
            extra += f"; task achievement/response: {pr['task_achievement']}"
        L.append(f"- Level {pr['band']}: structure: {pr['structure']}; vocabulary: {pr['vocab']}{extra}")
    return "\n".join(L)


def profile_block(spec, skill, band, inline):
    if not inline:
        return f"LEVEL PROFILE: use the profile for level {band} from the system prompt."
    pr = profile(spec[skill]["band_profiles"], band)
    third = f"fluency: {pr['fluency']}" if skill == "speaking" else f"coherence: {pr['coherence']}; task achievement/response: {pr.get('task_achievement', 'address the task fully and accurately')}"
    return f"LEVEL PROFILE: structure: {pr['structure']}; vocabulary: {pr['vocab']}; {third}."


def build_prompts(spec, hints, cell, wprompts):
    skill, inline = cell["skill"], spec["llm"]["taxonomy_mode"] == "inline_subset"
    ref = "" if inline else reference_block(spec, skill, hints)
    system = render(read_prompt(spec, f"{skill}_system.txt"), reference_block=ref).rstrip() + "\n"
    per, plan = cell["persona"], cell["plan"]
    common = dict(age=per["age"], years=per["years_english"],
                  profile_block=profile_block(spec, skill, cell["intended_band"], inline),
                  plan_block=plan_block(plan, hints, inline, cell, spec))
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
    dims = per.get("profile_dimensions", {})
    if dims:
        labels = {
            "grammar": "grammar accuracy/range",
            "lexical_resource": "lexical resource",
            "coherence": "coherence and cohesion",
            "task_response": "task response/achievement",
        }
        baseline = float(cell.get("learner_band", cell["intended_band"]))
        strengths, challenges, balanced = [], [], []
        for key, value in dims.items():
            label = labels.get(key, key.replace("_", " "))
            delta = float(value) - baseline
            if delta >= 0.5:
                strengths.append(label)
            elif delta <= -0.5:
                challenges.append(label)
            else:
                balanced.append(label)
        profile_lines = [
            "LEARNER-SPECIFIC PROFILE (individual variation within the target band):",
            f"- Stable learner ID: {cell.get('learner_id', 'not assigned')}",
            f"- This learner's observed Writing level: {baseline:.1f}; target response level: {cell['intended_band']:.1f}.",
        ]
        if strengths:
            profile_lines.append("- Relative strengths: " + ", ".join(strengths) + ".")
        if challenges:
            profile_lines.append("- Relative challenges: " + ", ".join(challenges) + ".")
        if balanced:
            profile_lines.append("- More typical/consistent areas: " + ", ".join(balanced) + ".")
        profile_lines.append("Reflect this profile subtly and naturally; do not mention scores, labels, or the profile in the answer.")
        user = user.rstrip() + "\n\n" + "\n".join(profile_lines) + "\n"
    return system, user


# ======================================================================= LLM call
def parse_json(s):
    if not isinstance(s, str) or not s.strip():
        raise ValueError("empty response")

    s = re.sub(
        r"^```(?:json)?|```$",
        "",
        s.strip(),
        flags=re.M
    ).strip()

    i = s.find("{")
    if i < 0:
        raise ValueError("no JSON object found")

    try:
        decoder = json.JSONDecoder(strict=False)
        data, _ = decoder.raw_decode(s[i:])
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")

    return data


class ModelLimited(RuntimeError):
    """Model bi gioi han chung (nhieu key cung 429) -> bo model nay, sang model ke tiep."""


def load_transformers_model(model_name):
    """Nap model Hugging Face truc tiep vao GPU, khong can server/API key."""
    with MODEL_LOCK:
        if model_name in MODEL_CACHE:
            return MODEL_CACHE[model_name]
        print(f"\n[Nap model] {model_name} ...", flush=True)
        tokenizer = AutoTokenizer.from_pretrained(
            model_name,
            trust_remote_code=True
        )

        quant_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
        )

        model = AutoModelForCausalLM.from_pretrained(
            model_name,
            quantization_config=quant_config,
            device_map="auto",
            low_cpu_mem_usage=True,
            trust_remote_code=True,
        )

        model.eval()
        MODEL_CACHE[model_name] = (tokenizer, model)
        print(f"[Da nap model] {model_name}", flush=True)
        return tokenizer, model


def unload_transformers_model(model_name=None):
    """Giai phong model trong MODEL_CACHE theo ten; None = giai phong tat ca."""
    with MODEL_LOCK:
        names = list(MODEL_CACHE) if model_name is None else [model_name]
        for name in names:
            cached = MODEL_CACHE.pop(name, None)
            if cached is not None:
                tokenizer, model = cached
                del model
                del tokenizer
                del cached
                print(f"[Giai phong model] {name}", flush=True)
        import gc
        gc.collect()
        if torch.cuda.is_available():
            for device_id in range(torch.cuda.device_count()):
                with torch.cuda.device(device_id):
                    torch.cuda.empty_cache()


def call_llm(spec, model_name, messages, min_new_tokens=0, max_new_tokens=None, max_input_tokens=None, temperature=None):
    """Sinh truc tiep bang Transformers. Tra ve (text, usage) nhu API call cu."""
    llm = spec["llm"]
    tokenizer, model = load_transformers_model(model_name)

    # Render template thanh text truoc, sau do tokenize rieng.
    # Cach nay tuong thich voi cac phien ban Transformers ma apply_chat_template
    # tra ve BatchEncoding thay vi tensor khi tokenize=True.
    rendered_prompt = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )
    tokenizer_kwargs = {"return_tensors": "pt", "add_special_tokens": False}
    if max_input_tokens is not None:
        tokenizer_kwargs.update({"truncation": True, "max_length": int(max_input_tokens)})
    encoded = tokenizer(rendered_prompt, **tokenizer_kwargs)
    input_device = model.get_input_embeddings().weight.device
    input_ids = encoded["input_ids"].to(input_device)
    attention_mask = encoded.get("attention_mask")
    if attention_mask is not None:
        attention_mask = attention_mask.to(input_device)
    input_tokens = int(input_ids.shape[-1])

    max_new_tokens = int(max_new_tokens if max_new_tokens is not None else llm.get("max_tokens", 1024))
    temperature = float(temperature if temperature is not None else llm.get("temperature", 0.7))
    top_p = float(llm.get("top_p", 0.9))
    gen_kwargs = {
        "max_new_tokens": max_new_tokens,
        "pad_token_id": tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id,
        "eos_token_id": tokenizer.eos_token_id,
        "use_cache": True,
    }
    if min_new_tokens > 0:                                   # chan EOS som: bai Writing phai du do dai toi thieu
        gen_kwargs["min_new_tokens"] = min(min_new_tokens, max_new_tokens - 1)
    if temperature > 0:
        gen_kwargs.update({"do_sample": True, "temperature": temperature, "top_p": top_p})
    else:
        gen_kwargs["do_sample"] = False

    # Generation tren cung mot model GPU duoc thuc hien lan luot de tranh tranh chap bo nho.
    with MODEL_LOCK, torch.inference_mode():
        generation_inputs = {"input_ids": input_ids}
        if attention_mask is not None:
            generation_inputs["attention_mask"] = attention_mask
        output_ids = model.generate(**generation_inputs, **gen_kwargs)
    new_tokens = output_ids[0, input_tokens:]
    content = tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
    if not content:
        raise RuntimeError(f"{model_name} tra ve noi dung rong")
    return content, {
        "tokens_in": input_tokens,
        "tokens_out": int(new_tokens.shape[-1]),
        "cached": 0,
    }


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
def validate_writing_flag(code, text, task_type):
    """Conservative structural checks. None means the flag cannot be verified reliably by rules."""
    low = text.lower()
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    overview = re.search(r"\b(overall|in general|it is clear that|it can be seen that|to summarise|to summarize)\b", low)
    stance = re.search(r"\b(i (?:strongly )?(?:agree|disagree|believe|think|would argue)|i am of the opinion|this essay (?:argues|will argue)|i support|i oppose)\b", low)
    if code.endswith("NO_OVERVIEW"):
        if task_type != "task1":
            return {"status": "unknown", "method": "not_applicable_to_task_type"}
        return {"status": "pass" if not overview else "fail", "method": "overview_marker_heuristic"}
    if code.endswith("MECHANICAL_LINKER"):
        linkers = re.findall(r"(?im)(?:^|[.!?]\s+)\s*(?:firstly|first of all|secondly|thirdly|moreover|furthermore|in addition|on the other hand|lastly|finally)\b", text)
        repeated = len(linkers) >= 2
        return {"status": "pass" if repeated else "fail", "method": "paragraph_initial_linker_heuristic"}
    if code.endswith("UNCLEAR_POSITION"):
        if task_type != "task2":
            return {"status": "unknown", "method": "not_applicable_to_task_type"}
        return {"status": "pass" if not stance else "fail", "method": "explicit_stance_marker_heuristic"}
    if code.endswith("POOR_PARAGRAPHING"):
        return {"status": "pass" if len(paras) < 3 else "fail", "method": "paragraph_count_heuristic"}
    # Data accuracy, idea development and lexical range require contextual assessment.
    return {"status": "unknown", "method": "requires_contextual_evaluator"}


def check_errors(errs, texts, plan, hints, spec, cell=None):
    """Validate SPANs exactly and FLAGs with explicit evidence; never count a declared FLAG as proof."""
    msgs, valid, bad, span_total = [], collections.Counter(), 0, 0
    for e in errs if isinstance(errs, list) else []:
        c = e.get("code")
        if c not in hints:
            msgs.append(f"unknown error code {c!r}; use only the planned codes")
            continue
        if hints[c].get("kind") == "flag":
            continue  # FLAG entries are declarations, validated below against final text.
        if hints[c]["kind"] == "span":
            span_total += 1
            key = e.get("id") if len(texts) > 1 or None not in texts else None
            sn = e.get("snippet", "")
            if not sn or key not in texts or sn not in texts[key]:
                bad += 1
                continue
        valid[c] += 1
    max_bad = float(spec["validation"].get("max_bad_snippet_rate", 0.0))
    if span_total and bad / span_total > max_bad:
        msgs.append(f"{bad} of {span_total} SPAN snippets are not exact substrings of the text; copy them verbatim")

    flag_results = {}
    task_type = cell.get("task_type", "") if cell else ""
    for c in plan.get("flags", []):
        # Structural FLAGs are Writing-only in this validator. Speaking retains its legacy declaration behavior.
        if c.startswith("WRI.") and None in texts:
            flag_results[c] = validate_writing_flag(c, texts[None], task_type)
            if flag_results[c]["status"] == "fail":
                msgs.append(f"planned structural weakness {c} was not present in the final text")

    planned = dict(plan.get("language", {}))
    verifiable_flags = [c for c, r in flag_results.items() if r["status"] != "unknown"]
    total = sum(planned.values()) + len(verifiable_flags)
    hit = sum(min(valid[c], n) for c, n in planned.items())
    hit += sum(1 for c in verifiable_flags if flag_results[c]["status"] == "pass")
    adherence = hit / total if total else 1.0
    if adherence < float(spec["validation"].get("min_adherence", 0.9)):
        miss = [f"{c} x{n} (found {valid[c]})" for c, n in planned.items() if valid[c] < n]
        msgs.append("planned errors missing: " + ", ".join(miss))
    return msgs, {"adherence": round(adherence, 3), "bad_snippets": bad,
                  "span_reported": span_total, "flag_validation": flag_results,
                  "unverified_flags": [c for c, r in flag_results.items() if r["status"] == "unknown"]}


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
    cap = spec["validation"].get("max_len_ratio", 1.2)
    if wc > cell["target_words"] * cap:
        errs.append(f"text has {wc} words, above the limit of {int(cell['target_words'] * cap)} (target {cell['target_words']}); shorten")
    errs += [f"text {m}" for m in text_rules(text)]
    m2, metrics = check_errors(data.get("errors"), {None: text}, cell["plan"], hints, spec, cell)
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
    m2, metrics = check_errors(data.get("errors"), texts, cell["plan"], hints, spec, cell)
    metrics["words"] = {f"p{k}": sum(v) for k, v in words.items()}
    return errs[:8] + m2, metrics


# ======================================================================= job runner
def job_id_for(spec, cell):
    """Fingerprint every input that can change generation or injection output."""
    skill = cell["skill"]
    inputs = {"spec": spec, "cell": cell, "prompt_version": spec.get("prompt_versions", {}).get(skill)}
    for name in (f"{skill}_system.txt", f"{skill}_user.txt"):
        fp = p(f"{spec['paths']['prompts_dir']}/{name}")
        inputs[name] = fp.read_text(encoding="utf-8") if fp.exists() else None
    for key in ("taxonomy", "error_hints", "writing_prompts", "speaking_bank"):
        fp = p(spec["paths"][key])
        inputs[key] = hashlib.sha256(fp.read_bytes()).hexdigest() if fp.exists() else None
    # Rule changes must invalidate cached outputs too.
    inputs["inject_errors.py"] = hashlib.sha256(Path(inject_errors.__file__).read_bytes()).hexdigest()
    payload = json.dumps(inputs, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:20]


def log_job(spec, row):
    with LOCK:
        fp = p(f"{spec['paths']['out_dir']}/gen_jobs.jsonl")
        fp.parent.mkdir(parents=True, exist_ok=True)
        with fp.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


_PRE = re.compile(r"^\s*(sure|certainly|of course|okay|ok|absolutely|here(?:'s| is| are)|below is)\b", re.I)
_SEP = re.compile(r"^\s*(?:-{3,}|\*{3,}|={3,}|_{3,})\s*$", re.M)
_CUT = re.compile(r"^\s*[\(\[]?(?:shortened|revised|simplified|shorter|short|alternative|improved)\s+(?:version|answer|response|text)\b[^\n]{0,40}$"
                  r"|^\s*(?:word count|notes?|explanation)\s*:[^\n]*$", re.I | re.M)
_TAIL = re.compile(r"^\s*(remember\b|note\b|please note|i hope|hope this|feel free|let'?s\b|keep in touch|now it'?s)", re.I)


def clean_writing(t):
    """Go loi chao / ghi chu cua model: 'Sure, here is...', '---', 'Shortened version:', 'Remember, ...', 'Let's ...'."""
    t = t.strip()
    m = _SEP.search(t)                                   # '---' => chi giu phan truoc
    if m and m.start() > 0:
        t = t[:m.start()].strip()
    m = _CUT.search(t)
    if m and m.start() > 0:
        t = t[:m.start()].strip()
    lines = t.split("\n")
    while lines and (not lines[0].strip() or _PRE.match(lines[0])
                     or (len(lines[0].split()) <= 25 and lines[0].rstrip().endswith(":"))):
        lines.pop(0)                                     # dong mo dau kieu 'Sure! Here is your revised response:'
    paras = [x.strip() for x in re.split(r"\n\s*\n", "\n".join(lines)) if x.strip()]
    while len(paras) > 1 and _TAIL.match(paras[-1]):     # doan cuoi chi la loi dan / keu goi
        paras.pop()
    return "\n\n".join(paras)


def parse_output(spec, cell, raw):
    """Writing (two_step): nhan van ban tho, KHONG can JSON (Qwen 7B hay hong JSON). Speaking: van parse JSON."""
    if not (two_step(spec) and cell["skill"] == "writing"):
        return parse_json(raw)
    t = re.sub(r"^```(?:\w+)?\s*|\s*```$", "", (raw or "").strip()).strip()
    if t.startswith("{"):                                   # model van tra JSON -> thu parse, hong thi cat bang regex
        try:
            obj = parse_json(t)
            strs = [v for v in obj.values() if isinstance(v, str) and v.strip()]
            if "text" in obj and isinstance(obj["text"], str):
                return {"text": clean_writing(obj["text"])}
            if strs:                                         # vd. "learner_answer": "..." -> lay chuoi dai nhat
                return {"text": clean_writing(max(strs, key=len))}
        except Exception:
            m = re.search(r'"(?:text|learner_answer|answer|essay)"\s*:\s*"(.*?)"\s*(?:,\s*"errors"|\}\s*$)', t, re.S)
            t = (m.group(1) if m else t.lstrip("{")).replace("\\n", "\n").replace('\\"', '"')
    t = clean_writing(re.sub(r"^(answer|essay|text)\s*:\s*", "", t, flags=re.I))
    if not t:
        raise ValueError("empty response")
    return {"text": t}


def inject_into(cell, data, attempt):
    """Buoc B: lay bai SACH do LLM viet, chen loi theo plan bang quy tac, ghi de data['text'/'answers'] + data['errors']."""
    writing = cell["skill"] == "writing"
    texts = {None: data["text"]} if writing else {a["id"]: a["text"] for a in data["answers"]}
    new, errors, info = inject_errors.inject(texts, cell["plan"], cell_seed(cell, attempt))
    if writing:
        data["text"] = new[None]
    else:
        for a in data["answers"]:
            a["text"] = new[a["id"]]
    data["errors"] = errors
    data["injection"] = info
    return data


# ======================================================================= band evaluator (Writing)
import math

WRITING_CRITERIA = ("task_achievement", "coherence_cohesion", "lexical_resource", "grammatical_range_accuracy")

# Condensed paraphrase of the public IELTS Writing band descriptors (bands 4-8; 9 = fully meets 8 with no real lapses).
_RUBRIC_TASK1 = """
TASK_ACHIEVEMENT (Task 1 - describe the visual accurately)
- 4: only a minimal response; few or no key features; data often wrong or irrelevant; no overview; may give personal opinion.
- 5: key features are mechanically listed or poorly selected; no clear overview; some data inaccurate; detail may be irrelevant or missing.
- 6: gives an overview and selects relevant key features, but detail is sometimes irrelevant, inaccurate or incomplete; some features are not highlighted well.
- 7: clear overview of the main trends or comparisons; key features clearly presented and highlighted, though some detail may be over- or under-covered.
- 8: all key features sensibly selected and fully covered; clear overview; data accurate; only occasional omissions.
Task 1 hard rules: no clear overview -> task_achievement must not exceed 5.0. Giving opinions, reasons or predictions not in the data -> penalise.
""".strip()

_RUBRIC_TASK2 = """
TASK_ACHIEVEMENT (Task 2 - task response: answer the question, take a position, develop ideas)
- 4: responds only minimally or tangentially; position unclear; ideas few, repetitive or irrelevant.
- 5: addresses only part of the question; a position is stated but not sustained; ideas are limited, underdeveloped or repetitive; conclusion weak or missing.
- 6: addresses all parts but unevenly; position is relevant but may become unclear; main ideas are extended, but support can be vague or irrelevant.
- 7: addresses all parts; clear position throughout; main ideas extended and supported, though development may be over-generalised or a point under-developed.
- 8: sufficiently addresses all parts; well-developed response with a clear position and relevant, extended, supported ideas; only occasional lapses.
Task 2 hard rules: no discernible position or a position that contradicts itself -> task_achievement must not exceed 5.0. Only part of the question answered -> must not exceed 5.5.
""".strip()

_RUBRIC_COMMON = """
COHERENCE_COHESION
- 4: ideas are not clearly sequenced; linking words are basic, repeated or wrong; paragraphing missing or confusing.
- 5: some organisation but no clear overall progression; linking is mechanical or faulty; paragraphing inadequate; reference words often unclear.
- 6: coherent overall with a clear progression; cohesive devices used but sometimes mechanical or faulty; paragraphing and referencing not always logical or clear.
- 7: logical organisation with clear progression throughout; a range of cohesive devices used appropriately, with some over- or under-use; each paragraph has a clear central topic.
- 8: logically sequenced; cohesion managed well; paragraphing is appropriate; only occasional lapses.

LEXICAL_RESOURCE (spelling is judged here)
- 4: very limited vocabulary, often repeated or copied from the task; frequent word-choice, word-form and spelling errors that may hinder understanding.
- 5: limited range, minimally adequate for the task; noticeable word-choice, word-formation and spelling errors that can strain the reader.
- 6: adequate range; attempts less common vocabulary with some inaccuracy; some spelling or word-formation errors that do not impede communication.
- 7: sufficient range for flexibility and precision; some less common items and collocations with occasional inaccuracy; few spelling or word-form errors.
- 8: wide range used fluently and flexibly; precise meanings; skilful use of uncommon items with rare slips.

GRAMMATICAL_RANGE_ACCURACY (punctuation is judged here)
- 4: very limited structures; subordinate clauses rare; errors are frequent and may hinder meaning; punctuation often faulty.
- 5: limited range; attempts complex sentences but they are often faulty; frequent errors may cause some difficulty; faulty punctuation.
- 6: mix of simple and complex sentences with limited flexibility; errors occur but rarely reduce communication; punctuation fairly accurate.
- 7: variety of complex structures; frequent error-free sentences; good control with a few errors; mostly accurate punctuation.
- 8: wide range of structures used flexibly; the majority of sentences are error-free; only occasional errors.
""".strip()

_RUBRIC_RULES = """
GENERAL RULES
- Each criterion carries equal weight. Score each criterion independently from the descriptors above, using 0.5 steps between 4.0 and 9.0.
- Judge ONLY the task and the response. Never infer a score from length, difficulty of wording or any requested level.
- If the response is clearly off-topic or does not address the task, task_achievement must not exceed 4.0.
- If the response is shorter than the stated minimum, penalise task_achievement. If it is below 80% of the minimum, it must not exceed 5.0.
- A response that is mostly memorised or generic phrases unrelated to the specific task: task_achievement 4.0 and lexical_resource must not exceed 5.0.
- In each rationale, cite 1-2 short pieces of concrete evidence from the response (a few words only).
- Do NOT output an overall band; it is computed afterwards.
""".strip()

_JSON_FORMAT = """
Return JSON only:
{"task_achievement": 6.0, "coherence_cohesion": 6.0, "lexical_resource": 6.0,
 "grammatical_range_accuracy": 6.0,
 "rationale": {"task_achievement": "...", "coherence_cohesion": "...",
               "lexical_resource": "...", "grammatical_range_accuracy": "..."}}
""".strip()


def official_overall(scores):
    """IELTS overall = mean of the 4 criteria, rounded to the nearest half band (x.25 -> x.5, x.75 -> next whole band)."""
    avg = sum(scores) / len(scores)
    return math.floor(avg * 2 + 0.5) / 2


def build_writing_rubric(task_type, words, min_words):
    ta = _RUBRIC_TASK1 if task_type == "task1" else _RUBRIC_TASK2
    label = "Task 1 (Academic report on a visual)" if task_type == "task1" else "Task 2 (Academic essay)"
    length = f"WORD COUNT: the response has {words} words; the minimum for this task is {min_words}."
    return (f"Assess the response using the four IELTS Academic Writing criteria, equally weighted. This is {label}.\n\n"
            f"{ta}\n\n{_RUBRIC_COMMON}\n\n{_RUBRIC_RULES}\n\n{length}\n\n{_JSON_FORMAT}")


def evaluate_writing_band(spec, evaluator_model, cell, text, wprompts):
    """Optional second-model estimate. This is calibration evidence, not an official IELTS score.
    The four criterion bands come from the evaluator LLM; overall_band is computed in code (IELTS rounding)."""
    task = wprompts[cell["task_id"]]
    task_type = cell["task_type"]
    words = count_words(text)
    min_words = int(cell["min_words"])
    rubric = build_writing_rubric(task_type, words, min_words)
    task_text = render_task(task)
    messages = [
        {"role": "system", "content": "You are an independent IELTS Academic Writing examiner. Apply the band descriptors strictly and cite evidence; do not be lenient or harsh by default."},
        {"role": "user", "content": f"{rubric}\n\nTASK:\n{task_text}\n\nCANDIDATE RESPONSE:\n{text}"},
    ]
    result, last_err, usage = None, None, {}
    for temp in (0.0, 0.3):                       # lan 2 doi nhiet do vi greedy se ra y het lan 1
        raw, usage = call_llm(
            spec, evaluator_model, messages, min_new_tokens=0,
            max_new_tokens=int(spec["llm"].get("evaluator_max_new_tokens", 640)),
            max_input_tokens=int(spec["llm"].get("evaluator_max_input_tokens", 6144)),
            temperature=temp,
        )
        try:
            cand = parse_json(raw)
            for key in WRITING_CRITERIA:
                value = cand.get(key)
                if not isinstance(value, (int, float)) or value < 4.0 or value > 9.0 or abs(value * 2 - round(value * 2)) > 1e-6:
                    raise ValueError(f"invalid evaluator field {key}: {value!r}")
            result = cand
            break
        except ValueError as ex:
            last_err = ex
    if result is None:
        raise last_err
    result["overall_band"] = official_overall([result[k] for k in WRITING_CRITERIA])
    result["overall_band_method"] = "mean_of_4_criteria_rounded_to_half_band"
    result["word_count"] = words
    result["min_words"] = min_words
    result["under_length"] = words < min_words
    result["evaluator_model"] = evaluator_model
    result["evaluation_type"] = "independent_model_estimate"
    return result, usage


# ======================================================================= ham phu cho run_cell
# ---- Gop doan: model 7B hay viet 5-9 doan; gop doan ngan nhat cho den khi <= max_par
def merge_paragraphs(text, max_par):
    paras = [x.strip() for x in re.split(r"\n\s*\n", text) if x.strip()]
    while len(paras) > max_par:
        i = min(range(len(paras) - 1), key=lambda k: len(paras[k]) + len(paras[k + 1]))
        paras[i:i + 2] = [paras[i] + " " + paras[i + 1]]
    return "\n\n".join(paras)


# ---- Feedback theo shortfall that cua injector (noi bang "mau cau can co", khong nhac toi loi)
SHORTFALL_HINT = {
    "GRA.PLURAL": "plural countable nouns after quantifiers, e.g. 'many countries', 'several sources', 'three years'",
    "GRA.SV_AGREEMENT": "a singular subject directly followed by is/was/has, e.g. 'Estoria was ...', 'The number of X is ...'",
    "GRA.WORD_ORDER": "adjective + noun pairs and adverbs such as 'also', 'often', e.g. 'a significant increase', 'they also use'",
    "GRA.FRAGMENT_RUN_ON": "sentences with 'while', 'because', 'although' or 'which' clauses, and sentences ending in a number or percentage",
    "GRA.ARTICLE": "noun phrases with a/an/the",
    "GRA.TENSE": "several verbs in the main tense of the answer",
    "GRA.PREPOSITION": "fixed expressions with prepositions, e.g. 'depend on', 'in recent years', 'in 2015'",
    "GRA.PUNCTUATION": "linking words followed by a comma, e.g. 'However,', 'In addition,'",
    "LEX.COLLOCATION": "common word pairs such as 'play an important role', 'sharp rise', 'heavy traffic'",
    "LEX.WORD_FORM": "words like 'economic', 'popular', 'important', 'development'",
    "LEX.SPELLING": "several longer words (7+ letters)",
    "LEX.WRONG_WORD": "verbs like 'rose', 'increase', 'bring', 'see'",
    "LEX.INFORMAL_REGISTER": "formal words such as 'However,', 'Moreover,', 'approximately', 'children'",
}


def shortfall_feedback(info):
    out = []
    for code, n in (info.get("shortfall") or {}).items():
        hint = SHORTFALL_HINT.get(code.split(".", 1)[1])
        if hint:
            out.append(f"include at least {n} more of: {hint}")
    return out


# ---- Nhan ung vien tot nhat khi chi lech "mem"
SOFT_PREFIXES = ("planned errors missing", "planned structural weakness")


def soft_acceptable(spec, cell, data, topic, metrics, other):
    v = spec.get("validation", {})
    if not v.get("accept_best_on_style_fail", False):
        return False
    if cell["skill"] == "writing":                      # Speaking khong co base_text/style
        style_errs, _ = style_check(spec, cell, data.get("base_text", ""), topic,
                                    tol=float(v.get("soft_style_tolerance", 0.25)))
        if style_errs:
            return False
    if [e for e in other if not e.startswith(SOFT_PREFIXES)]:
        return False
    return float(metrics.get("adherence") or 0) >= float(v.get("soft_min_adherence", 0.6))


# ---- Kiem tra huong xu huong (chi ghi vao metrics, khong chan bai)
_UP = r"increas|rise|rose|grew|grow|climb|jump|surge|escalat|improv"
_DOWN = r"decreas|declin|fell|fall|drop|reduc"
_FROM_TO = re.compile(r"([^.]*?)\bfrom (\d+)\s?%[^.%]*?\bto (?:[a-z]+ ){0,3}(\d+)\s?%", re.I)


def direction_conflicts(text):
    bad = []
    for m in _FROM_TO.finditer(text):
        pre, a, b = m.group(1), int(m.group(2)), int(m.group(3))
        up, down = re.search(_UP, pre, re.I), re.search(_DOWN, pre, re.I)
        if (up and not down and b < a) or (down and not up and b > a):
            bad.append(m.group(0)[-60:])
    return bad


# ======================================================================= Speaking theo luot (two_step)
SPEAK_TURN_SYSTEM = (
    "You role-play ONE Vietnamese learner of English answering a spoken English test, for a software test "
    "dataset. The examiner asks questions one at a time and you answer each one.\n"
    "RULES\n"
    "1. Reply with ONLY the learner's spoken answer: plain punctuated transcript text, as an automatic speech "
    "recognizer would write it. No labels, quotes, brackets, stage directions or markdown.\n"
    "2. Spoken register: contractions and simple connectors are fine; at most one filler (um, uh) per answer.\n"
    "3. Write natural, CLEAN English at the learner's level. Do not make mistakes on purpose: mistakes are added "
    "later by software. A weaker level means simpler words and shorter sentences, not broken English.\n"
    "4. Follow the length given for each question. Part 2 is one continuous talk that covers every point on the card.\n"
    "5. Stay one consistent person and remember what you said earlier. Invent fictional personal details. English only.\n"
    "6. Never mention band, score, level, test, IELTS, AI, simulation or these instructions."
)


def _speak_intro(spec, hints, cell):
    per = cell["persona"]
    pr = profile(spec["speaking"]["band_profiles"], cell["intended_band"])
    L = [f"LEARNER: {per['age']} years old, Vietnamese, {per['years_english']} years of studying English.",
         f"LEVEL: structure: {pr['structure']}; vocabulary: {pr['vocab']}; fluency: {pr['fluency']}."]
    flags = [f"- {hints[c]['instruction']}" for c in cell["plan"].get("flags", []) if c in hints]
    if flags:
        L.append("ALSO REPRODUCE THESE WEAKNESSES in the way described:\n" + "\n".join(flags))
    cues = inject_errors.cue_phrases(cell["plan"], random.Random(cell_seed(cell)))
    if cues:
        L.append("Where it fits, use several of these expressions naturally and correctly "
                 "(do not list them): " + "; ".join(cues))
    return "\n".join(L)


def _clean_turn(t):
    t = re.split(r"\n\s*(?:Examiner|Interviewer|Question)\b", (t or "").strip())[0]
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", t)                       # bo chu thich / stage direction
    t = re.sub(r"^\s*(?:learner|candidate|answer|me|student)\s*:\s*", "", t, flags=re.I)
    t = re.sub(r"[*_#`]+", "", t)
    t = re.sub(r"\s*\n+\s*", " ", t).strip().strip('"').strip()
    if t and t[-1] not in ".!?":                                      # bi cat do het token -> lui ve cuoi cau
        cut = max(t.rfind("."), t.rfind("?"), t.rfind("!"))
        if cut > len(t) * 0.5:
            t = t[:cut + 1]
    return re.sub(r"\s{2,}", " ", t)


def speak_by_turn(spec, model, cell, hints, attempt=1):
    """Sinh bai sach cho Speaking theo tung luot hoi-dap. Tra ve (raw_json, usage) nhu call_llm + parse_json cu."""
    wr = cell["word_ranges"]
    msgs = [{"role": "system", "content": SPEAK_TURN_SYSTEM}]
    intro = _speak_intro(spec, hints, cell)
    answers, usage = [], collections.Counter()
    scale = 1.0 + 0.12 * (attempt - 1)                                # moi lan retry ep dai hon mot chut
    for i, q in enumerate(cell["questions"]):
        part = q["part"]
        if part == 2:
            lo, hi = wr["p2"]
            ask = (f"Examiner (Part 2, cue card): {q['text']}\nTalk for about {cell['p2_target']} words "
                   f"({lo}-{hi}): one continuous answer that covers every point on the card.")
            min_tok, floor = int(lo * 1.25 * scale), int(lo * 0.9)
        else:
            lo, hi = wr[f"p{part}"]
            ask = f"Examiner (Part {part}): {q['text']}\nAnswer in about {lo}-{hi} words."
            min_tok, floor = int(lo * 1.0 * scale), int(lo * 0.8)
        user_txt = (intro + "\n\n" + ask) if i == 0 else ask
        text = ""
        for retry in range(2):                                        # ngan qua -> hoi lai 1 lan
            ask_now = user_txt if retry == 0 else (
                user_txt + f"\n(Your last answer was too short. Answer again in at least {lo} words.)")
            raw, u = call_llm(spec, model, msgs + [{"role": "user", "content": ask_now}],
                              min_new_tokens=min_tok, max_new_tokens=int(hi * 1.7) + 30)
            usage.update(u)
            text = _clean_turn(raw)
            if count_words(text) >= floor:
                break
        msgs += [{"role": "user", "content": user_txt}, {"role": "assistant", "content": text}]
        answers.append({"id": q["id"], "text": text})
    return json.dumps({"answers": answers}, ensure_ascii=False), dict(usage)


# ======================================================================= run_cell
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
    history = []
    # topic la tap STEM cua de bai; best = ung vien tot nhat (soft accept); last_errs = loi goc cua lan thu cuoi
    topic = frozenset()
    if cell["skill"] == "writing" and not mock:
        topic = frozenset(stem(w) for w in _WORD.findall(render_task(wprompts[cell["task_id"]])))
    best, last_errs = None, []
    for model in models:
        limited = False
        base = [system_message(spec, system), {"role": "user", "content": user}]
        msgs = list(base)
        for attempt in range(1, llm["max_attempts"] + 1):
            data, raw, errs, metrics = None, "", [], {}
            pre_errs, pre_metrics, other = [], {}, []
            for rr in range(llm["repair_rounds"] + 1):
                t0 = time.time()
                try:
                    if mock:
                        raw, u = mock_call(cell, hints)
                    elif cell["skill"] == "speaking" and two_step(spec):
                        raw, u = speak_by_turn(spec, model, cell, hints, attempt)
                    else:
                        raw, u = call_llm(
                            spec, model, msgs,
                            min_new_tokens=int(cell["min_words"] * 1.4) if two_step(spec) and cell["skill"] == "writing" else 0)
                except ModelLimited as ex:                    # gioi han chung -> sang model ke, nho 5 phut
                    limited = True
                    skip[model] = time.time() + llm.get("model_skip_s", 300)
                    errs = [f"API error: {ex}"]
                    print(f"  >> bo model {model} (gioi han chung), thu model ke tiep", file=sys.stderr)
                    log_job(spec, {"job_id": jid, "cell_id": cell["cell_id"], "model": model, "attempt": attempt,
                                   "status": "model_limited", "error": str(ex)[:300]})
                    break
                except Exception as ex:                       # loi Transformers/GPU: hien thi day du loai loi
                    err_detail = f"{type(ex).__name__}: {ex!r}"
                    errs = [f"Transformers error: {err_detail}"]
                    print(f"\n[LOI TRANSFORMERS] cell={cell['cell_id']} model={model} attempt={attempt}: {err_detail}", file=sys.stderr, flush=True)
                    traceback.print_exc()
                    log_job(spec, {"job_id": jid, "cell_id": cell["cell_id"], "model": model, "attempt": attempt,
                                   "status": "transformers_error", "error": err_detail[:1000]})
                    break
                calls += 1
                total.update(u)
                try:
                    data = parse_output(spec, cell, raw)
                    break
                except ValueError as ex:
                    errs = [f"invalid JSON ({ex})"]
                    msgs = msgs + [{"role": "assistant", "content": raw},
                                   {"role": "user", "content": "That was not valid JSON. Return only the corrected JSON object."}]
            if limited:
                break
            if data is not None and two_step(spec):
                if cell["skill"] == "writing":
                    flags = cell["plan"].get("flags", [])
                    target_par = 2 if "WRI.CC.POOR_PARAGRAPHING" in flags else style_limits(spec, cell)["max_par"]
                    data["text"] = merge_paragraphs(data.get("text", ""), target_par)
                    data["base_text"] = data.get("text", "")
                    if not mock:
                        pre_errs, pre_metrics = style_check(spec, cell, data.get("text", ""), topic)
                        if cell["task_type"] == "task1":
                            pre_metrics["data_direction_conflicts"] = direction_conflicts(data.get("text", ""))
                else:
                    data["base_answers"] = copy.deepcopy(data.get("answers"))
                try:
                    if not mock:
                        data = inject_into(cell, data, attempt)
                    else:
                        data["injection"] = {"planned": cell["plan"].get("language", {}), "injected": {},
                                             "unsupported": [], "shortfall": {}, "candidates": {}, "flags": {}}
                except (KeyError, TypeError) as ex:
                    errs, data = [f"bad JSON structure ({ex!r})"], None
            if data is not None:
                errs, metrics = validate(spec, hints, cell, data)
                if two_step(spec):
                    metrics["injection"] = {k: data["injection"].get(k) for k in
                                             ("planned", "injected", "shortfall", "unsupported", "severity_score",
                                              "affected_words", "injection_density", "flags_declared_not_verified")}
                    # Evaluator chay o phase rieng sau khi generation da hoan tat va generator duoc unload.
                    metrics["band_validation"] = {
                        "status": "pending_external_evaluator" if cell["skill"] == "writing" else "not_applicable",
                        "target_band": cell.get("intended_band"),
                        "estimated_band": None,
                        "band_drift": None,
                    }
                other = list(errs)                            # loi KHAC phong cach (do dai, snippet, adherence...)
                errs = pre_errs + errs
                metrics.update(pre_metrics)
            status = "ok" if data is not None and not errs else "invalid"
            last_errs = list(errs)                            # ban goc, truoc khi loc lam feedback
            history.append({"attempt": attempt, "status": status, "errors": errs[:5], "raw": raw[:2500]})
            log_job(spec, {"job_id": jid, "cell_id": cell["cell_id"], "model": model, "attempt": attempt,
                           "status": status, "errors": errs[:5], "metrics": metrics,
                           "latency_s": round(time.time() - t0, 2), **u})
            print(f"  [{cell['cell_id']}] attempt={attempt} status={status} two_step={two_step(spec)} "
                  f"words={metrics.get('words')} adherence={metrics.get('adherence')} "
                  f"injected={sum((data or {}).get('injection', {}).get('injected', {}).values()) if data else '-'} "
                  f"n_errors={len((data or {}).get('errors', [])) if data else '-'}\n"
                  f"      raw_head={raw[:160]!r}\n      errs={errs[:2]}", file=sys.stderr, flush=True)
            if status == "ok":
                rec = {"job_id": jid, "cell_id": cell["cell_id"], "status": "ok", "model": model,
                       "prompt_version": spec["prompt_versions"][cell["skill"]], "taxonomy_mode": llm["taxonomy_mode"],
                       "attempts": attempt, "calls": calls, "usage": dict(total), "metrics": metrics, "data": data}
                write_json(rawp, rec)
                return {"cell_id": cell["cell_id"], "job_id": jid, "status": "ok", "model": model,
                        "attempts": attempt, "metrics": metrics, "usage": dict(total)}

            # Soft accept: nho ung vien tot nhat (phai nam TRUOC khi loc errs de lam feedback)
            if (data is not None and errs and not mock and two_step(spec)
                    and soft_acceptable(spec, cell, data, topic, metrics, other)):
                cand = {"score": (len(errs), -float(metrics.get("adherence") or 0)), "model": model,
                        "attempt": attempt, "errs": list(errs),
                        "metrics": copy.deepcopy(metrics), "data": copy.deepcopy(data)}
                if best is None or cand["score"] < best["score"]:
                    best = cand

            # Loc loi "planned errors missing", roi them feedback theo shortfall that cua injector
            if data is not None and two_step(spec):
                errs = [e for e in errs if not e.startswith(("planned errors missing", "unknown error code"))
                        and "SPAN snippets" not in e]
                if cell["skill"] == "writing":
                    errs += shortfall_feedback(data.get("injection", {}))
            if data is not None and errs and two_step(spec) and cell["skill"] == "writing":
                msgs = [base[0], {"role": "user", "content": user + "\n\nA PREVIOUS DRAFT WAS REJECTED because:\n- "
                                  + "\n- ".join(errs) + "\nWrite a completely NEW answer that avoids these problems. "
                                  "Output only the learner's answer text: no greeting, no comments, no repetition of these instructions."}]
            elif data is not None and errs:
                msgs = base + [{"role": "assistant", "content": raw},
                               {"role": "user", "content": ("Rewrite the whole answer and fix these problems. Output ONLY the answer text, no JSON:\n- " if two_step(spec) and cell["skill"] == "writing" else "Fix these problems and return the full JSON object again:\n- ") + "\n- ".join(errs)}]

    # Khong dat hoan toan -> luu ung vien tot nhat (neu co), danh dau ro
    if best is not None:
        best["metrics"]["soft_accept"] = {"attempt": best["attempt"], "remaining_errors": best["errs"]}
        fv = best["metrics"].get("flag_validation", {})
        failed_flags = {c for c, r in fv.items() if r["status"] == "fail"}
        if failed_flags:                                      # bo nhan flag khong co that trong bai
            best["data"]["errors"] = [e for e in best["data"]["errors"]
                                      if not (e.get("code") in failed_flags and not e.get("snippet"))]
            best["data"].setdefault("injection", {})["flags_removed"] = sorted(failed_flags)
            best["metrics"]["soft_accept"]["flags_removed"] = sorted(failed_flags)
        rec = {"job_id": jid, "cell_id": cell["cell_id"], "status": "ok", "model": best["model"],
               "prompt_version": spec["prompt_versions"][cell["skill"]], "taxonomy_mode": llm["taxonomy_mode"],
               "attempts": best["attempt"], "calls": calls, "usage": dict(total),
               "metrics": best["metrics"], "data": best["data"], "accept_mode": "soft_best_candidate"}
        write_json(rawp, rec)
        return {"cell_id": cell["cell_id"], "job_id": jid, "status": "soft_ok", "model": best["model"],
                "attempts": best["attempt"], "metrics": best["metrics"], "usage": dict(total)}

    # Hard validation failures are never silently promoted to status=ok.
    final_errs = last_errs or errs                            # loi goc thay vi errs da bi loc
    write_json(rawp, {"job_id": jid, "cell_id": cell["cell_id"], "status": "failed",
                      "last_errors": final_errs, "last_raw": raw, "history": history})
    return {"cell_id": cell["cell_id"], "job_id": jid, "status": "failed", "errors": final_errs}


def run_evaluation_stage(spec, cells, wprompts):
    """Phase 2: nap evaluator sau generation; doc cac raw record da duoc validate."""
    evaluator_model = spec["llm"].get("band_evaluator_model")
    if not evaluator_model:
        if spec.get("validation", {}).get("require_band_validation", False):
            raise RuntimeError("require_band_validation=true nhung chua cau hinh llm.band_evaluator_model")
        print("[Evaluation] Bo qua: llm.band_evaluator_model chua duoc cau hinh", flush=True)
        return

    writing_cells = [c for c in cells if c["skill"] == "writing"]
    if not writing_cells:
        print("[Evaluation] Khong co writing cell nao de danh gia", flush=True)
        return
    print(f"\n[Evaluation] Nap evaluator: {evaluator_model} ({len(writing_cells)} writing cells)", flush=True)
    evaluated, failed = 0, 0
    try:
        for cell in writing_cells:
            rawp = p(f"{spec['paths']['out_dir']}/raw/{job_id_for(spec, cell)}.json")
            if not rawp.exists():
                continue
            record = read_json(rawp)
            if record.get("status") != "ok":
                continue
            data = record.get("data", {})
            text = data.get("text", "")
            if not text.strip():
                record.setdefault("metrics", {})["band_validation"] = {
                    "status": "evaluation_error", "error": "empty candidate response",
                    "target_band": cell.get("intended_band"), "evaluator_model": evaluator_model,
                }
                write_json(rawp, record)
                failed += 1
                continue
            try:
                evaluation, usage = evaluate_writing_band(spec, evaluator_model, cell, text, wprompts)
                target = float(cell["intended_band"])
                drift = round(float(evaluation["overall_band"]) - target, 1)
                max_drift = float(spec.get("validation", {}).get("max_band_drift", 1.0))
                record.setdefault("metrics", {})["band_validation"] = {
                    "status": "evaluated" if abs(drift) <= max_drift else "drift_exceeded_review",
                    "target_band": target,
                    "estimated_band": evaluation["overall_band"],
                    "band_drift": drift,
                    "criteria": {k: evaluation[k] for k in (
                        "task_achievement", "coherence_cohesion", "lexical_resource",
                        "grammatical_range_accuracy")},
                    "rationale": evaluation.get("rationale", {}),
                    "evaluator_model": evaluator_model,
                    "evaluation_type": "independent_model_estimate",
                    "overall_band_method": evaluation["overall_band_method"],
                    "word_count": evaluation["word_count"],
                    "under_length": evaluation["under_length"],
                    "max_band_drift": max_drift,
                }
                record["evaluation_usage"] = usage
                record["evaluation_model"] = evaluator_model
                write_json(rawp, record)
                evaluated += 1
                print(f"  [EVAL] {cell['cell_id']} target={target:.1f} "
                      f"estimated={evaluation['overall_band']:.1f} drift={drift:+.1f}", flush=True)
            except Exception as ex:
                record.setdefault("metrics", {})["band_validation"] = {
                    "status": "evaluation_error", "error": f"{type(ex).__name__}: {str(ex)[:300]}",
                    "target_band": cell.get("intended_band"), "evaluator_model": evaluator_model,
                }
                write_json(rawp, record)
                failed += 1
                print(f"  [EVAL ERROR] {cell['cell_id']}: {type(ex).__name__}: {ex}", file=sys.stderr, flush=True)
    finally:
        unload_transformers_model(evaluator_model)
    print(f"[Evaluation] Hoan tat: evaluated={evaluated}, failed={failed}", flush=True)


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
        unv = set(r["metrics"].get("unverified_flags", []))
        errors_out = []
        for e in d.get("errors", []):
            structural = not e.get("snippet")
            if structural and (c["skill"] == "speaking" or e.get("code") in unv):
                e = {**e, "verified": False}
            errors_out.append(e)
        common = {"cell_id": c["cell_id"], "skill": c["skill"], "job_id": r["job_id"], "model": r["model"],
                  "prompt_version": r["prompt_version"], "target_band": c.get("intended_band"),
                  "learner_id": c.get("learner_id"), "learner_band": c.get("learner_band"),
                  "learner_profile_mode": c.get("learner_profile_mode"),
                  "learner_profile": c.get("persona"),
                  "profile_dimensions": c.get("persona", {}).get("profile_dimensions"),
                  "replica_index": c.get("replica_index"), "split": c.get("split"),
                  "task_type": c.get("task_type"), "task_subtype": c.get("task_subtype"),
                  "task_id": c.get("task_id"),
                  "target_words": c.get("target_words"), "min_words": c.get("min_words"),
                  "plan": c.get("plan"), "metrics": r["metrics"],
                  "errors": errors_out, "unverified_flags": sorted(unv),
                  "accept_mode": r.get("accept_mode", "strict"),
                  "injection": d.get("injection", {})}
        if c["skill"] == "writing":
            common.update({"base_text": d.get("base_text"), "text": d["text"]})
        else:
            common["answers"] = d["answers"]
            common["base_answers"] = d.get("base_answers")
        rows.append(common)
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
    ap.add_argument("--phase", choices=["all", "generate", "evaluate"], default="all",
                    help="all=generate -> unload generator -> evaluate; generate/evaluate de chay rieng")
    ap.add_argument("--spec", default="spec.yaml")
    a = ap.parse_args()

    spec = load_spec(a.spec)
    print(f"[config] spec={a.spec} phase={a.phase} two_step={two_step(spec)} max_tokens={spec['llm'].get('max_tokens')}", flush=True)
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
            system, user = build_prompts(spec, hints, c, wprompts)
            print(f"===== {c['cell_id']} | mode={spec['llm']['taxonomy_mode']}\n--- SYSTEM (~{len(system)//4} tokens, co dinh)\n{system}"
                  f"--- USER (~{len(user)//4} tokens, doi theo cell)\n{user}")
        return

    if a.phase in ("all", "generate"):
        if not a.mock:
            bad = [m for sk in ("writing", "speaking") for m in spec["llm"]["models"][sk] if "REPLACE" in m]
            if bad:
                sys.exit("Chua dien model that trong spec.yaml (llm.models). Dung --mock de chay thu.")
            print("Backend: Hugging Face Transformers (khong can base_url/API key)")

        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            for r in ex.map(lambda c: safe_run(spec, hints, wprompts, c, a.mock, a.force), cells):
                u = r.get("usage", {})
                print(f"{r['cell_id']:9s} {r['status']:8s} {r.get('model', ''):24s} attempts={r.get('attempts', '-')} "
                      f"adherence={r.get('metrics', {}).get('adherence', '-')} in={u.get('tokens_in', 0)} "
                      f"cached={u.get('cached', 0)} out={u.get('tokens_out', 0)}" +
                      (f"  ERR: {r['errors'][:2]}" if r["status"] == "failed" else ""))

        # Bat buoc unload generator truoc khi evaluator duoc nap.
        unload_transformers_model()
        print("[Generation] Da giai phong toan bo generator cache.", flush=True)

    if a.phase in ("all", "evaluate") and not a.mock:
        run_evaluation_stage(spec, cells, wprompts)
    elif a.phase in ("all", "evaluate") and a.mock:
        print("[Evaluation] Bo qua trong mock mode.", flush=True)

    rows = collect(spec, a.stage, cells)
    print(f"-> {len(rows)} dap an ok -> {spec['paths']['out_dir']}/answers_{a.stage}.jsonl")


if __name__ == "__main__":
    main()
