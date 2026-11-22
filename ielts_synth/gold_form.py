#!/usr/bin/env python3
"""Phiếu chấm mù Writing cho giáo viên (docs/manual-grading-guideline.md).

Quy định 1.5.3 của đề tài: điểm chuẩn chỉ lấy từ giáo viên hoặc người có chứng chỉ
IELTS, có tên người chấm và ngày chấm. target_band là tham số sinh dữ liệu, không
phải điểm chuẩn, nên phiếu phải ẩn nó cùng model, hồ sơ học viên và lỗi đã chèn.

Bài được xáo trộn qua mọi đề và mang mã ẩn danh. Bảng mã -> cell_id nằm ở
blind_map-*.json, CHỈ điều phối giữ (đã gitignore).

    python ielts_synth/gold_form.py                 # lượt 1: toàn bộ bài
    python ielts_synth/gold_form.py --round 2       # lượt 2: chấm lại ~20%, mã mới
    python ielts_synth/gold_form.py --answers ../data/answers_full.json
"""

import argparse
import csv
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
GOLD = HERE / "gold"
RATERS = ("R1", "R2")
COLUMNS = ["code", "task", "TR", "CC", "LR", "GRA", "overall", "off_topic",
           "memorised_or_copied", "under_length", "notes", "rater_name", "rated_on", "round"]
MIN_WORDS = {"task1": 150, "task2": 250}

HEADER = """# Phiếu chấm Writing — lượt {round}

Thầy/cô chấm từng bài theo band descriptor công khai chính thức của IELTS Writing
(Task 1 hoặc Task 2 theo nhãn của bài). Quy trình đầy đủ:
`docs/manual-grading-guideline.md`.

**Chấm bốn tiêu chí, mỗi tiêu chí một số nguyên 0–9**: TR (Task Achievement với
Task 1, Task Response với Task 2), CC, LR, GRA. **Để trống cột overall**: điểm tổng
do script tính theo cách làm tròn của IELTS.

Đánh dấu thêm ba cột Có/Không:

* **off_topic**: bài lạc đề toàn phần hoặc phần lớn.
* **memorised_or_copied**: có dấu hiệu chép bài mẫu hoặc học thuộc; ghi đoạn nghi
  ngờ vào `notes`.
* **under_length**: dưới số từ tối thiểu (Task 1: 150, Task 2: 250). Số từ đếm sẵn
  in dưới mỗi bài để tham khảo.

Task 1 không có hình biểu đồ; số liệu của biểu đồ được in thành bảng ngay dưới đề.

Chấm độc lập, không trao đổi với người chấm khác và không dùng công cụ AI. Mỗi
người chấm điền file của mình (`...-R1.csv` hoặc `...-R2.csv`), ghi **tên người
chấm** và **ngày chấm** (YYYY-MM-DD) ở mọi dòng.

Các bài đã được xáo trộn và đổi mã, không xếp theo đề hay trình độ.

---
"""


def load_answers(path):
    """answers_full.json của ielts_synth là JSON Lines; chấp nhận cả mảng JSON."""
    text = Path(path).read_text(encoding="utf-8").strip()
    rows = json.loads(text) if text.startswith("[") else [json.loads(line) for line in text.splitlines() if line.strip()]
    return [r for r in rows if r.get("skill") == "writing"]


def load_prompts(path):
    prompts = json.loads(Path(path).read_text(encoding="utf-8"))
    return {t["task_id"]: t for t in prompts["task1"] + prompts["task2"]}


def data_table(task):
    data = task["data"]
    head = f"| {data['x_label']} | " + " | ".join(s["name"] for s in data["series"]) + " |"
    rule = "|" + " --- |" * (len(data["series"]) + 1)
    body = [f"| {x} | " + " | ".join(str(s["values"][i]) for s in data["series"]) + " |"
            for i, x in enumerate(data["x"])]
    return "\n".join([f"**{task['title']}** ({task['units']})", "", head, rule, *body])


def prompt_block(task):
    if task["task_type"] == "task1":
        return f"{task['instruction']}\n\n{data_table(task)}"
    return f"{task['statement']}\n\n{task['instruction']}"


def packet(rows, tasks, codes, rnd):
    by_cell = {r["cell_id"]: r for r in rows}
    lines = [HEADER.format(round=rnd)]
    for code, cell in codes.items():
        answer = by_cell[cell]
        task = tasks[answer["task_id"]]
        label = "Task 1" if answer["task_type"] == "task1" else "Task 2"
        words = len(answer["text"].split())
        lines += [f"\n## Bài {code} — {label}\n", "### Đề\n", prompt_block(task), "",
                  "### Bài làm\n", answer["text"], "",
                  f"_Số từ: {words} (tối thiểu {MIN_WORDS[answer['task_type']]}). "
                  f"Ghi kết quả cho bài {code} vào phiếu CSV của bạn._\n", "---"]
    return "\n".join(lines)


def pick_round2(rows, share, rng):
    """Chấm lại ~20%, rải đều qua các band để đo độ ổn định không lệch về một đầu."""
    target = max(1, round(len(rows) * share))
    by_band = {}
    for row in rows:
        by_band.setdefault(row["target_band"], []).append(row)
    for group in by_band.values():
        rng.shuffle(group)
    bands = sorted(by_band)
    rng.shuffle(bands)
    picked, depth = [], 0
    while len(picked) < target:
        for band in bands:
            if len(picked) < target and depth < len(by_band[band]):
                picked.append(by_band[band][depth])
        depth += 1
    return picked


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers", default=str(HERE / "data" / "answers_full.json"))
    parser.add_argument("--prompts", default=str(HERE / "data" / "inputs" / "writing_prompts.json"))
    parser.add_argument("--round", type=int, default=1, help="1 = chấm lần đầu, 2 = chấm lại sau >= 7 ngày")
    parser.add_argument("--resample", type=float, default=0.2)
    parser.add_argument("--out", default=str(GOLD))
    args = parser.parse_args(argv)

    rows = load_answers(args.answers)
    tasks = load_prompts(args.prompts)
    missing = sorted({r["task_id"] for r in rows} - set(tasks))
    if missing:
        raise SystemExit(f"Thiếu đề trong {args.prompts}: {missing}")
    if args.round == 2:
        rows = pick_round2(rows, args.resample, random.Random("writing-gold-resample"))
    # Seed theo lượt: lượt 2 đổi mã để người chấm không nhận ra bài cũ.
    order = sorted(rows, key=lambda r: r["cell_id"])
    random.Random(f"writing-gold-{args.round}").shuffle(order)
    codes = {f"W{args.round}-{i:03d}": r["cell_id"] for i, r in enumerate(order, 1)}
    by_cell = {r["cell_id"]: r for r in rows}

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"packet-writing-round{args.round}.md").write_text(packet(rows, tasks, codes, args.round), encoding="utf-8")
    for rater in RATERS:
        with (out / f"gold_label-writing-round{args.round}-{rater}.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(COLUMNS)
            for code, cell in codes.items():
                writer.writerow([code, by_cell[cell]["task_type"]] + [""] * 11 + [args.round])
    (out / f"blind_map-writing-round{args.round}.json").write_text(json.dumps(codes, indent=1), encoding="utf-8")

    print(f"{len(codes)} bài trong phiếu Writing, lượt {args.round}")
    print(f"  {out / f'packet-writing-round{args.round}.md'} -> gửi R1, R2")
    for rater in RATERS:
        print(f"  {out / f'gold_label-writing-round{args.round}-{rater}.csv'} -> {rater} điền")
    print(f"  {out / f'blind_map-writing-round{args.round}.json'} -> KHÔNG gửi, giữ lại để ghép")


if __name__ == "__main__":
    main()
