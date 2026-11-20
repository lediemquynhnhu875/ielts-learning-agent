#!/usr/bin/env python3
"""Match learner <-> dap an da sinh (Hungarian), roi dung attempt + timeline + turn Speaking.

  python match.py --stage pilot

Doc : data/learners.json, data/grid_<stage>.json, data/answers_<stage>.jsonl
Ghi : data/attempts_<stage>.jsonl          (cot giong bang attempt that, KHONG chua intended_band)
      data/synth_manifest_<stage>.jsonl    (seed, model, prompt_version, intended_band, persona, ke hoach loi...)
      data/speaking_turns_<stage>.jsonl    (luot noi cua candidate: text, t_start_s, duration_s, stt_confidence)
      data/asked_questions_<stage>.jsonl   (cau hoi cua examiner)
      data/match_report_<stage>.json
Quy tac: moi learner toi da 1 attempt benchmark / ky nang; cost = lech band + lech diem yeu + lech tuoi/nam hoc.
"""
import argparse
from datetime import datetime, timedelta

import numpy as np
from scipy.optimize import linear_sum_assignment

from common import count_words, load_spec, profile, read_json, read_jsonl, rng_for, write_json, write_jsonl

PENALTY = 1000.0


def weak_set(weak_keys, skill, spec):
    """Quy diem yeu (khoa dung chung) ve cung khong gian khoa, co tinh alias Speaking."""
    alias = spec["speaking"].get("alias", {}) if skill == "speaking" else {}
    return {alias.get(k, k) for k in weak_keys}


def cost_matrix(cells, learners, skill, spec):
    m = spec["match"]
    C = np.zeros((len(cells), len(learners)))
    for i, c in enumerate(cells):
        pw = weak_set(c["persona"]["weaknesses"], skill, spec)
        for j, l in enumerate(learners):
            gap = abs(l["bands"][skill] - c["intended_band"])
            lw = weak_set(l["weaknesses"], skill, spec)
            jac = len(pw & lw) / len(pw | lw) if pw | lw else 1.0
            C[i, j] = (m["w_band"] * gap / 0.5 + m["w_weakness"] * (1 - jac)
                       + m["w_age"] * abs(l["age"] - c["persona"]["age"]) / 10
                       + m["w_years"] * abs(l["years_english"] - c["persona"]["years_english"]) / 5)
            if gap > m["max_band_gap"] + 1e-9:
                C[i, j] += PENALTY
    return C


def session_window(l, end):
    lo = datetime.fromisoformat(l["placement_at"]) + timedelta(days=1)   # placement truoc practice
    hi = end - timedelta(days=1)
    return lo, hi


def build_speaking(cell, ans, started, spec, rng):
    m, prof = spec["match"], profile(spec["speaking"]["band_profiles"], cell["intended_band"])
    qmap = {q["id"]: q for q in cell["questions"]}
    t, turns, asked = 0.0, [], []
    k = m["stt_conf_concentration"]
    for i, a in enumerate(ans["answers"], 1):
        q = qmap[a["id"]]
        qdur = round(count_words(q["text"]) / m["examiner_wps"] + 0.4, 2)
        asked.append({"part": q["part"], "turn_index": i, "text": q["text"], "t_start_s": round(t, 2), "duration_s": qdur})
        t += qdur + 0.6
        if q["part"] == 2 and not any(x["part"] == 2 for x in turns):
            t += m["part2_prep_s"]                                   # 1 phut chuan bi
        w = count_words(a["text"])
        dur = round(w / prof["wps"] + prof["pause_s"] * (1 + w / 40) * rng.uniform(0.8, 1.2), 2)
        mu = prof["stt_conf"]
        conf = round(min(0.995, max(0.5, rng.betavariate(mu * k, (1 - mu) * k))), 3)
        turns.append({"part": q["part"], "turn_index": i, "question_id": a["id"], "text": a["text"],
                      "word_count": w, "t_start_s": round(t, 2), "duration_s": dur, "stt_confidence": conf})
        t += dur + 0.5
    return turns, asked, t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["pilot", "full"], default="pilot")
    ap.add_argument("--spec", default="spec.yaml")
    a = ap.parse_args()
    spec = load_spec(a.spec)
    out, seed = spec["paths"]["out_dir"], spec["project"]["seed"]
    learners = read_json(f"{out}/learners.json")
    cells = {c["cell_id"]: c for c in read_json(f"{out}/grid_{a.stage}.json")}
    answers = {r["cell_id"]: r for r in read_jsonl(f"{out}/answers_{a.stage}.jsonl")}
    end = datetime.fromisoformat(spec["project"]["virtual_end_date"] + "T00:00:00")

    attempts, manifest, turns_all, asked_all, report = [], [], [], [], {"warnings": [], "by_skill": {}}
    for skill in ("writing", "speaking"):
        cs = [cells[cid] for cid in cells if cells[cid]["skill"] == skill and cid in answers]
        skipped = [cid for cid in cells if cells[cid]["skill"] == skill and cid not in answers]
        if skipped:
            report["warnings"].append(f"{skill}: {len(skipped)} cell chua co dap an ok: {skipped}")
        if not cs:
            continue
        if len(cs) > len(learners):
            raise SystemExit("Nhieu cell hon learner")
        C = cost_matrix(cs, learners, skill, spec)
        ri, ci = linear_sum_assignment(C)
        gaps, jacs = [], []
        for n, (i, j) in enumerate(sorted(zip(ri, ci), key=lambda x: cs[x[0]]["cell_id"]), 1):
            c, l, ans = cs[i], learners[j], answers[cs[i]["cell_id"]]
            gap = abs(l["bands"][skill] - c["intended_band"])
            pw, lw = weak_set(c["persona"]["weaknesses"], skill, spec), weak_set(l["weaknesses"], skill, spec)
            jac = len(pw & lw) / len(pw | lw) if pw | lw else 1.0
            gaps.append(gap)
            jacs.append(jac)
            if gap > spec["match"]["max_band_gap"]:
                report["warnings"].append(f"{c['cell_id']}: lech band {gap} > {spec['match']['max_band_gap']} (learner {l['learner_id']})")
            rng = rng_for(seed, "attempt", c["cell_id"])
            aid = f"AT-{skill[0].upper()}-{a.stage[0].upper()}{n:04d}"
            lo, hi = session_window(l, end)
            started = lo + timedelta(seconds=rng.uniform(0, max(1, (hi - lo).total_seconds())))
            base = {"attempt_id": aid, "learner_id": l["learner_id"], "skill": skill, "cell_id": c["cell_id"]}
            if skill == "writing":
                mins = rng.uniform(*spec["match"]["writing_minutes"][c["task_type"]])
                submitted = started + timedelta(minutes=mins)
                attempts.append({**base, "task_id": c["task_id"], "task_type": c["task_type"], "text": ans["text"],
                                 "word_count": count_words(ans["text"]),
                                 "started_at": started.isoformat(timespec="seconds"),
                                 "submitted_at": submitted.isoformat(timespec="seconds"),
                                 "duration_s": round(mins * 60)})
            else:
                turns, asked, total = build_speaking(c, ans, started, spec, rng)
                submitted = started + timedelta(seconds=total)
                attempts.append({**base, "exam_set_id": c["exam_set_id"], "cue_card_id": c["cue_card_id"],
                                 "started_at": started.isoformat(timespec="seconds"),
                                 "submitted_at": submitted.isoformat(timespec="seconds"),
                                 "duration_s": round(total),
                                 "word_count": sum(t["word_count"] for t in turns)})
                turns_all += [{"attempt_id": aid, **t} for t in turns]
                asked_all += [{"attempt_id": aid, **q} for q in asked]
            manifest.append({**base, "is_synthetic": True, "source": "llm_generated", "set": c["stage"], "split": c["split"],
                             "intended_band": c["intended_band"], "persona": c["persona"], "plan": c["plan"],
                             "self_reported_errors": ans["errors"], "metrics": ans["metrics"], "job_id": ans["job_id"],
                             "model": ans["model"], "prompt_version": ans["prompt_version"], "seed": c["seed"],
                             "learner_band_skill": l["bands"][skill], "band_gap": gap,
                             "weakness_overlap": round(jac, 3), "learner_weaknesses": l["weaknesses"],
                             "gold_label": None})        # gold do giao vien cham (quy dinh 1.5.3), khong dung diem LLM
        report["by_skill"][skill] = {"n": len(cs), "mean_band_gap": round(float(np.mean(gaps)), 3),
                                     "max_band_gap": float(np.max(gaps)), "mean_weakness_jaccard": round(float(np.mean(jacs)), 3)}
    write_jsonl(f"{out}/attempts_{a.stage}.jsonl", attempts)
    write_jsonl(f"{out}/synth_manifest_{a.stage}.jsonl", manifest)
    write_jsonl(f"{out}/speaking_turns_{a.stage}.jsonl", turns_all)
    write_jsonl(f"{out}/asked_questions_{a.stage}.jsonl", asked_all)
    write_json(f"{out}/match_report_{a.stage}.json", report)
    print(f"{len(attempts)} attempts ({len(turns_all)} speaking turns)")
    for sk, r in report["by_skill"].items():
        print(f"  {sk}: {r}")
    for w in report["warnings"]:
        print("  WARN", w)


if __name__ == "__main__":
    main()
