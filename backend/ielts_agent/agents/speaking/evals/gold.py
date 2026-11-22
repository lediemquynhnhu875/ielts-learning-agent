"""Chốt điểm chuẩn (gold) từ hai người chấm và người phân xử.

Quy tắc theo docs/manual-grading-guideline.md:

* Mỗi tiêu chí là số nguyên 0–9. Điểm tổng không chấm tay mà tính bằng trung bình
  các tiêu chí, làm tròn tới 0,5 theo cách IELTS (.25 lên .5, .75 lên số nguyên).
* |R1 − R2| = 0 → giữ nguyên; = 1 → trung bình; ≥ 2 → chuyển R3.
* Cả bài chuyển R3 khi điểm tổng của R1 và R2 lệch nhau ≥ 1,0.
* R3 chấm mù; gold của tiêu chí được phân xử = trung vị R1, R2, R3.
* Writing có cờ Có/Không (`--flags off_topic memorised_or_copied`): hai người đánh
  khác nhau thì cả bài chuyển R3, cờ cuối cùng theo đa số ba người.

    python -m ielts_agent.agents.speaking.evals.gold adjudicate --set benchmark --round 1
    python -m ielts_agent.agents.speaking.evals.gold finalize   --set benchmark --round 1
    python -m ielts_agent.agents.speaking.evals.gold adjudicate --dir ielts_synth/gold --set writing \
        --criteria TR CC LR GRA --flags off_topic memorised_or_copied

`adjudicate` kiểm tra phiếu R1/R2, in độ đồng thuận (tính trước khi phân xử) và tạo
`adjudication-<set>-round<N>.csv` cho R3. File đó không chứa điểm R1/R2 để R3 chấm mù.
`finalize` đọc thêm phiếu R3 và ghi `gold-<set>-round<N>.csv`.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOLD_DIR = HERE.parent / "synth" / "out" / "gold"
SPEAKING_CRITERIA = ("FC", "LR", "GRA")
WRITING_CRITERIA = ("TR", "CC", "LR", "GRA")
WRITING_FLAGS = ("off_topic", "memorised_or_copied")
ADJ_COLUMNS = ["code", "criterion", "R3", "reason", "rater_name", "rated_on"]
YES = {"có", "co", "yes", "y", "1", "true"}
NO = {"không", "khong", "no", "n", "0", "false"}


def parse_flag(value):
    value = (value or "").strip().lower()
    return True if value in YES else False if value in NO else None


def ielts_round(value):
    """Làm tròn điểm tổng theo IELTS: 5,25 → 5,5; 6,75 → 7,0; 6,125 → 6,0."""
    return math.floor(value * 2 + 0.5) / 2


def overall(bands):
    return ielts_round(statistics.fmean(bands))


def sheet_path(folder, which, rnd, rater):
    return Path(folder) / f"gold_label-{which}-round{rnd}-{rater}.csv"


def read_sheet(path, criteria, flags=()):
    """Đọc phiếu một người chấm. Trả (điểm theo mã bài, danh sách lỗi).

    Dòng chưa chấm (mọi tiêu chí trống) bị bỏ qua; dòng chấm dở hoặc sai định dạng
    được báo lỗi, không lặng lẽ dùng.
    """
    scores, errors = {}, []
    with Path(path).open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            code = row["code"]
            raw = {c: (row.get(c) or "").strip() for c in criteria}
            if not any(raw.values()):
                continue
            problems = []
            bands = {}
            for c, v in raw.items():
                try:
                    band = float(v)
                except ValueError:
                    problems.append(f"{c} trống hoặc không phải số")
                    continue
                if band != int(band) or not 0 <= band <= 9:
                    problems.append(f"{c}={v} phải là số nguyên 0–9")
                bands[c] = int(band)
            marks = {f: parse_flag(row.get(f)) for f in flags}
            problems += [f"{f} phải là Có/Không" for f, v in marks.items() if v is None]
            if not (row.get("rater_name") or "").strip():
                problems.append("thiếu rater_name")
            if not (row.get("rated_on") or "").strip():
                problems.append("thiếu rated_on")
            if problems:
                errors.append(f"{Path(path).name} {code}: " + "; ".join(problems))
            else:
                scores[code] = {"bands": bands, "flags": marks, "rater": row["rater_name"].strip(),
                                "notes": (row.get("notes") or "").strip()}
    return scores, errors


def compare(r1, r2, criteria, flags=()):
    """Quyết định theo guideline cho từng bài có đủ hai phiếu."""
    plan = {}
    for code in sorted(set(r1) & set(r2)):
        a, b = r1[code]["bands"], r2[code]["bands"]
        flag_split = [f for f in flags if r1[code]["flags"][f] != r2[code]["flags"][f]]
        whole = abs(overall(list(a.values())) - overall(list(b.values()))) >= 1.0 or bool(flag_split)
        decision = {}
        for c in criteria:
            gap = abs(a[c] - b[c])
            decision[c] = ("adjudicate" if whole or gap >= 2 else "mean" if gap == 1 else "agreed")
        for f in flags:
            decision[f] = "adjudicate" if whole else "agreed"
        plan[code] = {"whole_paper": whole, "flag_split": flag_split, "criteria": decision}
    return plan


def agreement(r1, r2, plan, criteria, flags=()):
    """Độ đồng thuận R1–R2, tính trước khi phân xử (mục 8 của guideline)."""
    from ielts_agent.agents.speaking.evals.grading_eval import qwk

    codes = sorted(plan)
    out = {"papers": len(codes),
           "papers_to_r3": sum(any(v == "adjudicate" for v in p["criteria"].values()) for p in plan.values()),
           "whole_paper_to_r3": sum(p["whole_paper"] for p in plan.values())}
    if not codes:
        return out
    for c in criteria:
        a = [r1[k]["bands"][c] for k in codes]
        b = [r2[k]["bands"][c] for k in codes]
        out[c] = {"qwk": qwk(a, b), "exact": round(sum(x == y for x, y in zip(a, b)) / len(codes), 3),
                  "within_1": round(sum(abs(x - y) <= 1 for x, y in zip(a, b)) / len(codes), 3)}
    a = [overall(list(r1[k]["bands"].values())) for k in codes]
    b = [overall(list(r2[k]["bands"].values())) for k in codes]
    out["overall"] = {"qwk": qwk(a, b), "within_0_5": round(sum(abs(x - y) <= 0.5 for x, y in zip(a, b)) / len(codes), 3)}
    for f in flags:
        out[f] = {"exact": round(sum(r1[k]["flags"][f] == r2[k]["flags"][f] for k in codes) / len(codes), 3),
                  "yes_R1": sum(r1[k]["flags"][f] for k in codes), "yes_R2": sum(r2[k]["flags"][f] for k in codes)}
    out["papers_to_r3_rate"] = round(out["papers_to_r3"] / len(codes), 3)
    out["gold_reliability_limited"] = out["overall"]["qwk"] is not None and out["overall"]["qwk"] < 0.6
    return out


def load_pair(folder, which, rnd, criteria, flags=()):
    r1, e1 = read_sheet(sheet_path(folder, which, rnd, "R1"), criteria, flags)
    r2, e2 = read_sheet(sheet_path(folder, which, rnd, "R2"), criteria, flags)
    return r1, r2, e1 + e2


def adjudicate(folder, which, rnd, criteria, flags=()):
    r1, r2, errors = load_pair(folder, which, rnd, criteria, flags)
    if errors:
        raise SystemExit("Phiếu có lỗi, sửa trước khi đối chiếu:\n  " + "\n  ".join(errors))
    missing = sorted(set(r1) ^ set(r2))
    plan = compare(r1, r2, criteria, flags)
    path = Path(folder) / f"adjudication-{which}-round{rnd}.csv"
    rows = [[code, c, "", "", "", ""] for code, p in plan.items() for c in (*criteria, *flags)
            if p["criteria"][c] == "adjudicate"]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(ADJ_COLUMNS)
        writer.writerows(rows)
    stats = agreement(r1, r2, plan, criteria, flags)
    if missing:
        stats["only_one_rater"] = missing
    (Path(folder) / f"agreement-{which}-round{rnd}.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    return path, rows, stats


def read_adjudication(path, flags=()):
    rulings, errors = {}, []
    if not Path(path).exists():
        return rulings, errors
    with Path(path).open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            value = (row.get("R3") or "").strip()
            if not value:
                errors.append(f"{row['code']} {row['criterion']}: R3 chưa chấm")
                continue
            if row["criterion"] in flags:
                parsed = parse_flag(value)
                if parsed is None:
                    errors.append(f"{row['code']} {row['criterion']}: R3={value} phải là Có/Không")
                    continue
            elif not value.isdigit() or not 0 <= int(value) <= 9:
                errors.append(f"{row['code']} {row['criterion']}: R3={value} phải là số nguyên 0–9")
                continue
            else:
                parsed = int(value)
            if not (row.get("rater_name") or "").strip() or not (row.get("rated_on") or "").strip():
                errors.append(f"{row['code']} {row['criterion']}: thiếu rater_name hoặc rated_on")
                continue
            rulings[(row["code"], row["criterion"])] = parsed
    return rulings, errors


def finalize(folder, which, rnd, criteria, flags=()):
    r1, r2, errors = load_pair(folder, which, rnd, criteria, flags)
    rulings, adj_errors = read_adjudication(Path(folder) / f"adjudication-{which}-round{rnd}.csv", flags)
    plan = compare(r1, r2, criteria, flags)
    for code, p in plan.items():
        for c in (*criteria, *flags):
            if p["criteria"][c] == "adjudicate" and (code, c) not in rulings:
                adj_errors.append(f"{code} {c}: cần R3 nhưng chưa có trong file phân xử")
    errors += sorted(set(adj_errors))
    if errors:
        raise SystemExit("Chưa chốt được gold:\n  " + "\n  ".join(errors))
    path = Path(folder) / f"gold-{which}-round{rnd}.csv"
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["code", *criteria, "overall", *flags, "sources"])
        for code, p in plan.items():
            gold, sources = {}, []
            for c in criteria:
                a, b = r1[code]["bands"][c], r2[code]["bands"][c]
                how = p["criteria"][c]
                gold[c] = (statistics.median([a, b, rulings[(code, c)]]) if how == "adjudicate"
                           else a if how == "agreed" else (a + b) / 2)
                sources.append(f"{c}:{'median' if how == 'adjudicate' else how}")
            marks = []
            for f in flags:
                a, b = r1[code]["flags"][f], r2[code]["flags"][f]
                # Hai người khớp thì giữ; lệch thì R3 là phiếu quyết định đa số.
                marks.append("Có" if (a if a == b else rulings[(code, f)]) else "Không")
            writer.writerow([code, *(gold[c] for c in criteria), overall(list(gold.values())), *marks, ";".join(sources)])
    return path, len(plan)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["adjudicate", "finalize"])
    parser.add_argument("--set", default="benchmark", dest="which", help="bộ phiếu, ví dụ benchmark")
    parser.add_argument("--round", type=int, default=1)
    parser.add_argument("--dir", default=str(GOLD_DIR), help="thư mục chứa phiếu")
    parser.add_argument("--criteria", nargs="+", default=list(SPEAKING_CRITERIA),
                        help="Writing dùng: TR CC LR GRA")
    parser.add_argument("--flags", nargs="*", default=[],
                        help="Writing dùng: off_topic memorised_or_copied")
    args = parser.parse_args(argv)
    if args.command == "adjudicate":
        path, rows, stats = adjudicate(args.dir, args.which, args.round, args.criteria, args.flags)
        print(json.dumps(stats, ensure_ascii=False, indent=1))
        print(f"{len(rows)} tiêu chí cần R3 -> {path}")
        if stats.get("gold_reliability_limited"):
            print("CẢNH BÁO: QWK R1–R2 ở điểm tổng < 0,6; ghi rõ gold có độ tin cậy hạn chế trong báo cáo.")
    else:
        path, n = finalize(args.dir, args.which, args.round, args.criteria, args.flags)
        print(f"Đã chốt gold cho {n} bài -> {path}")


if __name__ == "__main__":
    main()
