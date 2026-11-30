#!/usr/bin/env python3
"""Sinh learner + persona + luoi (grid) bang code, KHONG goi LLM.

  python build_grid.py --spec spec_transformers.yaml --stage pilot  # 30 Writing + 4 Speaking
  python build_grid.py --spec spec_transformers.yaml --stage full   # 75 Writing + 18 Speaking

Dau ra (data/): learners.json, grid_<stage>.json
"""
import argparse
import collections
from datetime import datetime, timedelta

from common import (clip, code_for, load_hints, load_spec, load_taxonomy, p, profile,
                    read_json, rng_for, round_half, tier, write_json)

SKILLS = ["reading", "listening", "writing", "speaking"]
PREFIX = {"writing": "WRI", "speaking": "SPE"}


# ----------------------------------------------------------------- persona / learner
def wsample(rng, keys, weights, n):
    keys, weights, out = list(keys), list(weights), []
    for _ in range(min(n, len(keys))):
        i = rng.choices(range(len(keys)), weights)[0]
        out.append(keys.pop(i))
        weights.pop(i)
    return out


def sample_weaknesses(rng, spec, band):
    t = tier(band)
    if t == "low":
        n = rng.choice([3, 4])
    elif t == "mid":
        n = rng.choices([2, 3, 4], [0.25, 0.5, 0.25])[0]
    else:
        n = rng.choice([2, 3])
    pool = spec["weakness_pool"]
    return wsample(rng, [x["key"] for x in pool], [x["weight"] for x in pool], n)


def sample_persona(rng, spec, band):
    lo, hi = spec["population"]["age"]
    return {
        "age": int(clip(round(rng.gauss(24, 4)), lo, hi)),
        "years_english": int(clip(round(rng.gauss(3 + (band - 4) * 1.8, 1.8)), 1, 15)),
        "weaknesses": sample_weaknesses(rng, spec, band),
    }


def build_learners(spec):
    pop, prj = spec["population"], spec["project"]
    seed = prj["seed"]
    rng = rng_for(seed, "learners")
    raw = []
    for b, k in pop["forced_overall"].items():
        raw += [float(b)] * int(k)
    while len(raw) < pop["n_learners"]:
        raw.append(clip(rng.gauss(pop["overall_mean"], pop["overall_sd"]), pop["band_min"], pop["band_max"]))
    rng.shuffle(raw)

    end = datetime.fromisoformat(prj["virtual_end_date"] + "T00:00:00")
    start = end - timedelta(weeks=prj["timeline_weeks"])
    td = pop["target_dist"]
    tkeys, tw = [float(k) for k in td], list(td.values())
    th = pop["theta"]
    learners = []
    for i, r in enumerate(raw, 1):
        lr = rng_for(seed, "learner", i)
        lo, hi = pop["band_min"], pop["band_max"]
        overall = clip(round_half(r), lo, hi)
        bands = {s: clip(round_half(r + lr.gauss(0, pop["skill_noise_sd"])), lo, hi) for s in SKILLS}
        persona = sample_persona(lr, spec, overall)
        target = lr.choices(tkeys, tw)[0]
        if target == 7.5:                       # "7.5 tro len"
            target = lr.choice([7.5, 8.0])
        target = min(9.0, max(target, overall + pop["min_target_gap"]))
        joined = start + timedelta(days=lr.uniform(0, prj["join_window_weeks"] * 7))
        placement = joined + timedelta(hours=lr.uniform(1, 48))
        learners.append({
            "learner_id": f"L-{i:04d}", "is_synthetic": True, "native_language": "vi",
            "age": persona["age"], "years_english": persona["years_english"],
            "overall_band": overall, "bands": bands,
            "theta": {s: round((b - th["center"]) * th["scale"], 3) for s, b in bands.items()},
            "target_band": target,
            "hours_per_week": clip(round_half(4 + lr.lognormvariate(1.6, 0.6)), 4, 20),
            "rest_days": lr.choice(pop["rest_days"]),
            "exam_date": (end + timedelta(days=lr.randint(pop["exam_weeks"][0] * 7, pop["exam_weeks"][1] * 7))).date().isoformat(),
            "joined_at": joined.isoformat(timespec="seconds"),
            "placement_at": placement.isoformat(timespec="seconds"),
            "weaknesses": persona["weaknesses"],
            # Hybrid learner profile: overall skill level plus learner-specific variation.
            "profile_dimensions": {
                dim: round_half(clip(lr.gauss(bands["writing"], 0.85), 4.0, 9.0))
                for dim in ("grammar", "lexical_resource", "coherence", "task_response")
            },
        })
    return learners


# ----------------------------------------------------------------- ke hoach loi
def make_plan(rng, spec, hints, skill, band, task, words, persona):
    prefix, S = PREFIX[skill], spec[skill]
    prof, t = profile(S["band_profiles"], band), tier(band)
    span = [c for c, h in hints.items() if c.startswith(prefix + ".") and h["kind"] == "span"]
    pers = {code_for(spec, prefix, k) for k in persona["weaknesses"]}
    pl = spec["plan"]
    hb = {code_for(spec, prefix, k) for k in pl["high_band_generic"]}
    weights = []
    for c in span:
        if c in pers:
            weights.append(pl["persona_weight"])
        elif t == "high" and c not in hb:
            weights.append(0.0)
        else:
            weights.append(pl["generic_weight"])
    dens = rng.uniform(prof["err_lo"], prof["err_hi"])
    n = max(1, round(dens * words / 100))
    cap = max(3, -(-n * 3 // 10))                # moi ma toi da ~30% tong so loi -> tranh don mot loai
    counts, w = collections.Counter(), list(weights)
    for _ in range(n):
        if sum(w) <= 0:
            w = list(weights)
        i = rng.choices(range(len(span)), w)[0]
        counts[span[i]] += 1
        if counts[span[i]] >= cap:
            w[i] = 0.0
    pool = S["flag_pools"][task][t] if skill == "writing" else S["flag_pools"][t]
    pool = [c for c in pool if c in hints]
    k = min(rng.randint(*prof["flags"]), len(pool))
    return {"language": dict(sorted(counts.items())), "flags": sorted(rng.sample(pool, k)),
            "density_target": round(dens, 2), "n_language": n}


# ----------------------------------------------------------------- chon de
def pick(rng, items, usage, gusage, gkey, exclude):
    cands = [x for x in items if x["task_id"] not in exclude] or items
    cands = sorted(cands, key=lambda x: (usage[x["task_id"]], gusage[x[gkey]], rng.random()))
    c = cands[0]
    usage[c["task_id"]] += 1
    gusage[c[gkey]] += 1
    return c


def persona_from_learner(learner):
    """Keep a stable identity/profile across all tasks assigned to this learner."""
    return {
        "age": learner["age"],
        "years_english": learner["years_english"],
        "weaknesses": list(learner["weaknesses"]),
        "profile_dimensions": dict(learner.get("profile_dimensions", {})),
    }


def select_writing_learners(learners, bands, n_per_band, seed):
    """Select distinct learners for each anchor band; reuse them across tasks."""
    rng = rng_for(seed, "writing_learner_assignment")
    available = list(learners)
    selected = {}
    for band in bands:
        # Prefer learners whose observed Writing skill is closest to the target band.
        ranked = sorted(
            available,
            key=lambda learner: (
                abs(float(learner["bands"]["writing"]) - float(band)),
                rng.random(),
            ),
        )
        chosen = ranked[:n_per_band]
        if len(chosen) < n_per_band:
            raise ValueError(
                f"Not enough distinct learners for band {band}: "
                f"need {n_per_band}, got {len(chosen)}"
            )
        selected[float(band)] = chosen
        chosen_ids = {x["learner_id"] for x in chosen}
        available = [x for x in available if x["learner_id"] not in chosen_ids]
    return selected


def choose_writing_tasks(spec, stage, t1, t2, seed):
    """Choose a small base task set, then cross it with all target bands and learners."""
    cfg = spec.get("generation_grid", {})
    if stage == "pilot":
        counts = cfg.get("pilot_tasks_per_type", {"task1": 1, "task2": 1})
    else:
        counts = cfg.get("full_tasks_per_type", spec["full"].get("writing_per_band", {"task1": 2, "task2": 3}))

    rng = rng_for(seed, "writing_task_selection", stage)
    usage, g1, g2 = collections.Counter(), collections.Counter(), collections.Counter()
    selected, used = [], set()
    for task_type, items, gusage, gkey in (
        ("task1", t1, g1, "chart_type"),
        ("task2", t2, g2, "question_type"),
    ):
        count = int(counts.get(task_type, 0))
        for _ in range(count):
            candidates = [x for x in items if x["task_id"] not in used]
            if not candidates:
                candidates = items
            if not candidates:
                raise ValueError(f"No Writing prompts available for {task_type}")
            chosen = pick(rng, candidates, usage, gusage, gkey, set())
            used.add(chosen["task_id"])
            selected.append((task_type, chosen))
    return selected


def writing_cells(spec, stage, hints):
    seed, W = spec["project"]["seed"], spec["writing"]
    wp = read_json(spec["paths"]["writing_prompts"])
    t1 = [x for x in wp["task1"] if x["chart_type"] in W["task1_allowed_types"]]
    t2 = wp["task2"]

    cfg = spec.get("generation_grid", {})
    bands = [float(b) for b in cfg.get("bands", [4.0, 5.0, 6.0, 7.0, 8.0])]
    n_per_band = int(cfg.get("learners_per_task_band", 3))
    learners = read_json(f"{spec['paths']['out_dir']}/learners.json")
    learner_groups = select_writing_learners(learners, bands, n_per_band, seed)
    tasks = choose_writing_tasks(spec, stage, t1, t2, seed)

    # In full mode, split by prompt/task_id so the same prompt never leaks across splits.
    task_split = {pr["task_id"]: "test" for _, pr in tasks}
    if stage == "full" and len(tasks) > 1:
        rng_split = rng_for(seed, "writing_task_split")
        n_dev = max(1, round(len(tasks) * float(cfg.get("dev_task_fraction", 0.2))))
        dev_ids = {pr["task_id"] for _, pr in rng_split.sample(tasks, min(n_dev, len(tasks)))}
        task_split.update({tid: ("dev" if tid in dev_ids else "test") for tid in task_split})

    cells = []
    n = 0
    for task_type, pr in tasks:
        subtype = pr["chart_type"] if task_type == "task1" else pr["question_type"]
        for band in bands:
            for replica, learner in enumerate(learner_groups[band], 1):
                n += 1
                rng = rng_for(seed, "wcell", stage, pr["task_id"], band, learner["learner_id"])
                persona = persona_from_learner(learner)
                words = rng.randint(*W["length"][task_type])
                cells.append({
                    "cell_id": f"W-{'P' if stage == 'pilot' else 'F'}-{n:04d}",
                    "stage": stage,
                    "skill": "writing",
                    "task_type": task_type,
                    "task_id": pr["task_id"],
                    "task_subtype": subtype,
                    "intended_band": band,
                    "learner_id": learner["learner_id"],
                    "learner_band": float(learner["bands"]["writing"]),
                    "learner_profile_mode": "hybrid",
                    "replica_index": replica,
                    "split": "pilot" if stage == "pilot" else task_split[pr["task_id"]],
                    "persona": persona,
                    "target_words": words,
                    "min_words": W["min_words"][task_type],
                    "plan": make_plan(rng, spec, hints, "writing", band, task_type, words, persona),
                    "seed": seed,
                })
    return cells

def speaking_cells(spec, stage, hints):
    seed, S = spec["project"]["seed"], spec["speaking"]
    qb = read_json(spec["paths"]["speaking_bank"])
    topics = {t["id"]: t for t in qb["topics"]}
    cards = {c["id"]: c for c in qb["cue_cards"]}
    sets = qb["exam_sets"]
    if stage == "pilot":
        bands = [float(b) for b in spec["pilot"]["speaking"]]
    else:
        bands = [pr["band"] for pr in S["band_profiles"] for _ in range(spec["full"]["speaking_per_band"])]
    set_use, used_by_band, cells = collections.Counter(), collections.defaultdict(set), []
    for n, band in enumerate(bands, 1):
        rng = rng_for(seed, "scell", stage, n)
        cands = sorted([s for s in sets if s["id"] not in used_by_band[band]],
                       key=lambda s: (set_use[s["id"]], rng.random())) or sets
        es = cands[0]
        set_use[es["id"]] += 1
        used_by_band[band].add(es["id"])
        qs, k = [], 1
        for tid in es["part1_topics"][:S["part1_topics_per_set"]]:
            pool = topics[tid]["questions"]
            for i in sorted(rng.sample(range(len(pool)), S["part1_questions_per_topic"])):
                qs.append({"id": f"p1-{k}", "part": 1, "topic": tid, "text": pool[i]})
                k += 1
        c = cards[es["cue_card_id"]]
        cue = f"{c['text']} You should say: " + "; ".join(c["points"]) + f"; {c['explain']}"
        qs.append({"id": "p2-1", "part": 2, "topic": c["id"], "text": cue})
        for i, q in enumerate(qb["part3_bank"][c["id"]][:S["part3_questions"]], 1):
            qs.append({"id": f"p3-{i}", "part": 3, "topic": c["id"], "text": q})
        prof = profile(S["band_profiles"], band)
        persona = sample_persona(rng, spec, band)
        n1 = sum(q["part"] == 1 for q in qs)
        n3 = sum(q["part"] == 3 for q in qs)
        p2_target = rng.randint(*prof["p2"])
        exp_words = n1 * sum(prof["p1"]) / 2 + p2_target + n3 * sum(prof["p3"]) / 2
        cells.append({
            "cell_id": f"S-{'P' if stage == 'pilot' else 'F'}-{n:03d}", "stage": stage,
            "skill": "speaking", "exam_set_id": es["id"], "cue_card_id": c["id"],
            "intended_band": band, "split": "pilot" if stage == "pilot" else "test",
            "persona": persona, "questions": qs,
            "word_ranges": {"p1": prof["p1"], "p2": prof["p2"], "p3": prof["p3"]}, "p2_target": p2_target,
            "plan": make_plan(rng, spec, hints, "speaking", band, None, exp_words, persona), "seed": seed})
    return cells


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["pilot", "full"], default="pilot")
    ap.add_argument("--spec", default="spec.yaml")
    a = ap.parse_args()
    spec = load_spec(a.spec)
    tax = load_taxonomy(spec["paths"]["taxonomy"])
    hints = load_hints(spec["paths"]["error_hints"], tax)
    out = spec["paths"]["out_dir"]

    learners = build_learners(spec)
    write_json(f"{out}/learners.json", learners)
    cells = writing_cells(spec, a.stage, hints) + speaking_cells(spec, a.stage, hints)
    write_json(f"{out}/grid_{a.stage}.json", cells)

    print(f"learners: {len(learners)} -> {out}/learners.json")
    print("  overall band :", dict(sorted(collections.Counter(l['overall_band'] for l in learners).items())))
    print("  writing band :", dict(sorted(collections.Counter(l['bands']['writing'] for l in learners).items())))
    print("  target band  :", dict(sorted(collections.Counter(l['target_band'] for l in learners).items())))
    print(f"grid[{a.stage}]: {len(cells)} cells -> {out}/grid_{a.stage}.json")
    for c in cells:
        pl = c["plan"]
        extra = c.get("task_id") or c.get("exam_set_id")
        print(f"  {c['cell_id']} {c['skill']:8s} band {c['intended_band']} {extra:12s} "
              f"errors={pl['n_language']:2d} flags={len(pl['flags'])} split={c['split']}")


if __name__ == "__main__":
    main()
