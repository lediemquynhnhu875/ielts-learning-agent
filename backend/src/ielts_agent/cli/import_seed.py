import csv, os
from pathlib import Path
import psycopg
from dotenv import load_dotenv

load_dotenv(override=True)
CSV_DIR = Path("data_uc06/csv")


def read(name):
    with open(CSV_DIR / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def nn(v):
    return None if v is None or v == "" else v

def build_rep_map():
    rows = sorted(read("srs_review.csv"), key=lambda r: (r["card_id"], r["reviewed_at"]))
    m, last = {}, {}
    for r in rows:
        before = last.get(r["card_id"], 0)
        after = before + 1 if int(r["quality"]) >= 3 else 0
        m[r["id"]] = (before, after)
        last[r["card_id"]] = after
    return m


REP = build_rep_map()
# (file, bảng, {cột DB: tên cột CSV hoặc hàm})
SPECS = [
    ("learner.csv", "learner", {"id": "id", "external_ref": "label"}),
    ("taxonomy_error.csv", "taxonomy_error", {
        "code": "code", "node_code": "node_code",
        "taxonomy_version": "taxonomy_version",
        "label": lambda r: r["code"],
        "description": lambda r: f"Imported from seed ({r['code']})",
        "deprecated": "deprecated"}),
    ("learner_goal.csv", "learner_goal", {
        "id": "id", "learner_id": "learner_id", "target_band": "target_band",
        "exam_date": "exam_date", "hours_per_week": "hours_per_week",
        "rest_days": "rest_days"}),
    ("placement_result.csv", "placement_result", {
        "id": "run_id", "learner_id": "learner_id",
        "overall_estimate": "overall_estimate",
        "recommended_focus": "recommended_focus"}),
    ("placement_skill_result.csv", "placement_skill_result", {
        "id": "id", "placement_result_id": "run_id", "skill": "skill",
        "band_estimate": "band_estimate", "band_low": "band_low",
        "band_high": "band_high", "confidence": "confidence"}),
    ("memory_entry.csv", "memory_entry", {
        c: c for c in ["id", "learner_id", "weakness_key", "skill", "category",
                       "weakness", "count", "mastery", "status",
                       "first_seen", "last_seen"]}),
    ("memory_evidence.csv", "memory_evidence", {
        "id": "id", "entry_id": "entry_id",
        "attempt_id": lambda r: None,  # chưa có bảng attempt
        "quote_or_item_id": "quote_or_item_id", "recorded_at": "recorded_at"}),
    ("srs_card.csv", "srs_card", {
        c: c for c in ["id", "learner_id", "entry_id", "word", "meaning",
                       "collocation", "example", "ease", "repetitions",
                       "interval_days", "due_date"]}),
     ("srs_review.csv", "srs_review", {
        "id": "id", "card_id": "card_id", "learner_id": "learner_id",
        "quality": "quality", "reviewed_at": "reviewed_at",
        "ease_before": "ease_before", "ease_after": "ease_after",
        "repetitions_before": lambda r: REP[r["id"]][0],
        "repetitions_after": lambda r: REP[r["id"]][1],
        "interval_before": "interval_before", "interval_after": "interval_after",
        "due_date_before": "due_date_before", "due_date_after": "due_date_after"}),
]

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:  # 1 transaction, lỗi thì rollback hết
    for fname, table, mapping in SPECS:
        cols = list(mapping)
        sql = (f"INSERT INTO {table} ({','.join(cols)}) "
               f"VALUES ({','.join(['%s'] * len(cols))}) ON CONFLICT DO NOTHING")
        n = 0
        for r in read(fname):
            vals = [nn(src(r) if callable(src) else r[src]) for src in mapping.values()]
            try:
                n += conn.execute(sql, vals).rowcount
            except Exception as e:
                print(f"\nLỖI ở {fname}, dòng id={r.get('id') or r.get('code')}:\n{e}")
                raise SystemExit(1)
        print(f"{table:24s} +{n}")
        if table == "taxonomy_error":  # replaced_by tự tham chiếu, cập nhật sau
            for r in read(fname):
                if nn(r.get("replaced_by")):
                    conn.execute("UPDATE taxonomy_error SET replaced_by=%s WHERE code=%s",
                                 (r["replaced_by"], r["code"]))
    print("\nXong, đã commit.")