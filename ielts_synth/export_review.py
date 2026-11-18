#!/usr/bin/env python3
"""Xuat form kiem tra loi (Pilot A) - nguoi kiem tra KHONG thay band/persona.

  python export_review.py --stage pilot
Ghi: data/review_texts_<stage>.md, review_errors_<stage>.csv, review_attempts_<stage>.csv, review_key_<stage>.json (giu bi mat)
"""
import argparse
import csv

from common import load_spec, load_taxonomy, p, read_json, read_jsonl, rng_for, write_json


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["pilot", "full"], default="pilot")
    ap.add_argument("--spec", default="spec.yaml")
    a = ap.parse_args()
    spec = load_spec(a.spec)
    out, seed = spec["paths"]["out_dir"], spec["project"]["seed"]
    tax = load_taxonomy(spec["paths"]["taxonomy"])
    attempts = {x["attempt_id"]: x for x in read_jsonl(f"{out}/attempts_{a.stage}.jsonl")}
    manifest = read_jsonl(f"{out}/synth_manifest_{a.stage}.jsonl")
    turns = read_jsonl(f"{out}/speaking_turns_{a.stage}.jsonl")
    asked = read_jsonl(f"{out}/asked_questions_{a.stage}.jsonl")
    wp = read_json(spec["paths"]["writing_prompts"])
    wtask = {t["task_id"]: t for t in wp["task1"] + wp["task2"]}

    order = list(manifest)
    rng_for(seed, "review-order", a.stage).shuffle(order)
    key, md, err_rows, att_rows = {}, [], [], []
    for i, m in enumerate(order, 1):
        rid = f"R{i:02d}"
        key[rid] = {"attempt_id": m["attempt_id"], "cell_id": m["cell_id"], "intended_band": m["intended_band"]}
        at = attempts[m["attempt_id"]]
        md.append(f"## {rid} ({m['skill']})\n")
        if m["skill"] == "writing":
            t = wtask[at["task_id"]]
            md.append("**Task:** " + (t.get("statement") or t.get("instruction", "")) + "\n")
            md.append(at["text"] + "\n")
        else:
            qa = {q["turn_index"]: q for q in asked if q["attempt_id"] == at["attempt_id"]}
            for tr in [t for t in turns if t["attempt_id"] == at["attempt_id"]]:
                md.append(f"**Examiner (Part {tr['part']}):** {qa[tr['turn_index']]['text']}\n\n**Candidate:** {tr['text']}\n")
        for c, n in m["plan"]["language"].items():
            snips = [e["snippet"] for e in m["self_reported_errors"] if e["code"] == c and e.get("snippet")]
            err_rows.append([rid, "planned", c, tax[c]["label"], n, " | ".join(snips), "", "", "", ""])
        for c in m["plan"]["flags"]:
            err_rows.append([rid, "planned_flag", c, tax[c]["label"], 1, "", "", "", "", ""])
        att_rows.append([rid, m["skill"], "", "", "", ""])
    p(f"{out}/review_texts_{a.stage}.md").write_text("\n".join(md), encoding="utf-8")
    with p(f"{out}/review_errors_{a.stage}.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["review_id", "kind", "code", "label", "planned_count", "llm_snippets",
                    "present_YN", "correct_type_YN", "better_code_if_wrong", "natural_1_5"])
        w.writerows(err_rows)
    with p(f"{out}/review_attempts_{a.stage}.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["review_id", "skill", "unplanned_error_codes", "errors_per_100w_estimate", "realism_1_5", "human_written_YN"])
        w.writerows(att_rows)
    write_json(f"{out}/review_key_{a.stage}.json", key)
    print(f"{len(order)} bai -> review_texts / review_errors / review_attempts ({a.stage}); review_key_*.json giu rieng")


if __name__ == "__main__":
    main()
