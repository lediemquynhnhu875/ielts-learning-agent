"""Kiểm tra bộ chấm phát âm trên máy (pronunciation_local) bằng lỗi cài sẵn.

Người đọc thu mỗi câu trong planted_errors.json hai lần: một bản đọc chuẩn và một bản
cố tình mắc đúng các lỗi đã liệt kê. Vì biết trước lỗi nằm ở từ nào, script đo được:

- recall: bộ chấm đánh dấu được bao nhiêu từ có lỗi cài, và có nhận đúng âm bị sai không;
- báo nhầm: tỉ lệ từ không có lỗi cài nhưng vẫn bị đánh dấu;
- phone_accuracy của bản lỗi có thấp hơn bản chuẩn của cùng người, cùng câu không.

Âm chuẩn lấy từ chính câu mẫu, không qua STT, nên chỉ kiểm tra phần nhận âm vị và căn
chỉnh. Không gọi API, không tốn quota.

    python -m ielts_agent.modules.speaking.evals.planted_errors script > phieu-thu-am.md
    python -m ielts_agent.modules.speaking.evals.planted_errors check
    python -m ielts_agent.modules.speaking.evals.planted_errors run --audio ../data/planted-audio

Thư mục audio: mỗi người một thư mục con, tên file `<mã câu>-clean.<đuôi>` hoặc
`<mã câu>-error.<đuôi>`, ví dụ `nhu/s01-clean.m4a`, `nhu/s01-error.m4a`. Nhận wav, m4a,
mp3, webm, ogg, flac. Kết quả ghi vào evals/out/planted_errors/ (report.json, report.md).
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys

from ielts_agent.modules.speaking import pronunciation_local as pl

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "planted_errors.json"
OUT = HERE / "out" / "planted_errors"
AUDIO_SUFFIXES = {".wav", ".m4a", ".mp3", ".webm", ".ogg", ".flac", ".aac", ".mp4"}
VARIANTS = ("clean", "error")


# ---------- manifest ----------

def load_manifest(path=MANIFEST):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sentence_words(text):
    return [pl.normalise_word(w) for w in text.split() if pl.normalise_word(w)]


def validate(manifest, lexicon=None):
    """Lỗi trong manifest khiến phép đo vô nghĩa: từ không có trong CMUdict, lỗi cài
    thực ra là biến thể giọng được chấp nhận, câu quá ngắn để được chấm."""
    lexicon = lexicon if lexicon is not None else pl.pronouncing_dictionary()
    problems, seen = [], set()
    for s in manifest["sentences"]:
        sid = s["id"]
        if sid in seen:
            problems.append(f"{sid}: trùng mã câu")
        seen.add(sid)
        words = sentence_words(s["text"])
        known = [w for w in words if pl.reference_variants(w, lexicon)]
        if len(known) < pl.MIN_SCORED_WORDS:
            problems.append(f"{sid}: chỉ {len(known)} từ có trong CMUdict, cần ít nhất {pl.MIN_SCORED_WORDS}")
        for e in s["errors"]:
            word = e["word"]
            if words.count(word) != 1:
                problems.append(f"{sid}/{word}: từ có lỗi cài phải xuất hiện đúng một lần trong câu")
                continue
            variants = pl.reference_variants(word, lexicon)
            if not variants:
                problems.append(f"{sid}/{word}: không có trong CMUdict")
                continue
            if e["kind"] == "sub":
                hits = [(p, st) for v in variants for p, st in v if p == e["expected"]]
                if not hits:
                    problems.append(f"{sid}/{word}: không có âm /{e['expected']}/ trong cách đọc chuẩn")
                elif all(pl.substitution_cost(p, st, e["said"]) < 1 for p, st in hits):
                    problems.append(f"{sid}/{word}: /{e['expected']}/→/{e['said']}/ là biến thể được chấp nhận, không tính là lỗi")
            elif e["kind"] == "drop_final":
                if any(v[-1][0] != e["expected"] for v in variants):
                    problems.append(f"{sid}/{word}: có cách đọc chuẩn không kết thúc bằng /{e['expected']}/")
                if e["expected"] in pl.VOWELS or e["expected"] == "ɹ":
                    problems.append(f"{sid}/{word}: bỏ /{e['expected']}/ cuối không bị tính là lỗi")
            else:
                problems.append(f"{sid}/{word}: kind phải là sub hoặc drop_final")
    return problems


def recording_sheet(manifest):
    lines = ["# Phiếu thu âm kiểm tra phát âm", "",
             "Mỗi câu thu **hai file** trong một thư mục mang tên bạn (không dấu, ví dụ `nhu/`):", "",
             "- `<mã>-clean`: đọc chuẩn nhất có thể, tốc độ bình thường.",
             "- `<mã>-error`: đọc sai **đúng và chỉ** các lỗi trong bảng, các từ khác đọc như bản clean.", "",
             "Thu nơi yên tĩnh, điện thoại cách miệng khoảng 20 cm, không đọc liền hai câu vào một file. "
             "Nếu lỡ không mắc lỗi cài hoặc mắc thêm lỗi khác, thu lại file đó.", ""]
    for s in manifest["sentences"]:
        lines += [f"## {s['id']}", "", f"> {s['text']}", "", "| Từ | Cách đọc sai |", "| --- | --- |"]
        lines += [f"| **{e['word']}** | {e.get('hint', '')} |" for e in s["errors"]]
        lines += [""]
    return "\n".join(lines)


# ---------- audio ----------

def load_audio(path):
    """Giải mã về mono 16 kHz float32, giống server.audio_info."""
    import av
    import numpy as np
    chunks = []
    with av.open(str(path)) as container:
        stream = next(s for s in container.streams if s.type == "audio")
        resampler = av.AudioResampler(format="flt", layout="mono", rate=pl.SAMPLE_RATE)
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1).copy())
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1).copy())
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype="float32")


def find_recordings(audio_dir, manifest):
    ids = {s["id"] for s in manifest["sentences"]}
    found, skipped = [], []
    for path in sorted(Path(audio_dir).rglob("*")):
        if not path.is_file() or path.suffix.lower() not in AUDIO_SUFFIXES:
            continue
        sid, _, variant = path.stem.rpartition("-")
        if sid not in ids or variant not in VARIANTS:
            skipped.append(str(path))
            continue
        speaker = path.parent.name if path.parent != Path(audio_dir) else "unknown"
        found.append({"path": path, "speaker": speaker, "sentence": sid, "variant": variant})
    return found, skipped


# ---------- scoring ----------

def score_recording(report, sentence, variant):
    """So kết quả bộ chấm với lỗi đã cài trong một bản thu."""
    row = {"status": report.get("status"), "phone_accuracy": (report.get("scores") or {}).get("phone_accuracy"),
           "words_scored": report.get("words_scored", 0), "planted": [], "false_alarms": []}
    if report.get("status") != "assessed":
        return row
    flagged = {}
    for m in report.get("mispronounced_words", []):
        flagged.setdefault(pl.normalise_word(m["word"]), m)
    planted = {e["word"]: e for e in sentence["errors"]} if variant == "error" else {}
    for word, e in planted.items():
        hit = flagged.get(word)
        sound = False
        if hit:
            expected, heard = hit["expected"].split(), [] if hit["heard"] == "∅" else hit["heard"].split()
            if e["kind"] == "sub":
                sound = heard.count(e["expected"]) < expected.count(e["expected"])
            else:
                sound = not heard or heard[-1] != e["expected"]
        row["planted"].append({"word": word, "kind": e["kind"],
                               "error": f"/{e['expected']}/→/{e.get('said', '∅')}/",
                               "detected": bool(hit), "sound_correct": sound,
                               "heard": hit["heard"] if hit else None})
    row["false_alarms"] = [{"word": w, "expected": m["expected"], "heard": m["heard"]}
                           for w, m in flagged.items() if w not in planted]
    # Từ được chấm nhưng không có lỗi cài: mẫu số cho tỉ lệ báo nhầm.
    row["clean_words"] = max(0, row["words_scored"] - len(planted))
    return row


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3)]


def rate(k, n):
    return {"k": k, "n": n, "rate": round(k / n, 3) if n else None, "ci95": wilson(k, n)}


def aggregate(rows):
    assessed = [r for r in rows if r["status"] == "assessed"]
    planted = [p for r in assessed for p in r["planted"]]
    by_type = defaultdict(list)
    for p in planted:
        by_type[p["error"] if p["kind"] == "sub" else "bỏ âm cuối"].append(p)
    fa = {}
    for variant in VARIANTS:
        group = [r for r in assessed if r["variant"] == variant]
        fa[variant] = rate(sum(len(r["false_alarms"]) for r in group), sum(r["clean_words"] for r in group))
    pairs = defaultdict(dict)
    for r in assessed:
        pairs[(r["speaker"], r["sentence"])][r["variant"]] = r["phone_accuracy"]
    complete = [p for p in pairs.values() if len(p) == 2]
    lower = sum(p["error"] < p["clean"] for p in complete)
    mean = lambda xs: round(sum(xs) / len(xs), 3) if xs else None
    speakers = defaultdict(list)
    for p, r in ((p, r) for r in assessed for p in r["planted"]):
        speakers[r["speaker"]].append(p["detected"])
    return {
        "recordings": len(rows), "assessed": len(assessed),
        "not_assessed": [{"file": r["file"], "status": r["status"]} for r in rows if r["status"] != "assessed"],
        "planted_errors": len(planted),
        "recall_word": rate(sum(p["detected"] for p in planted), len(planted)),
        "recall_sound": rate(sum(p["sound_correct"] for p in planted), len(planted)),
        "recall_by_error": {k: rate(sum(p["detected"] for p in v), len(v)) for k, v in sorted(by_type.items())},
        "recall_by_speaker": {k: rate(sum(v), len(v)) for k, v in sorted(speakers.items())},
        "false_alarm": fa,
        "phone_accuracy": {"clean_mean": mean([p["clean"] for p in complete]),
                           "error_mean": mean([p["error"] for p in complete]),
                           "pairs": len(complete), "error_lower": lower},
        "missed": [{"file": r["file"], "word": p["word"], "error": p["error"]}
                   for r in assessed for p in r["planted"] if not p["detected"]],
    }


def pct(r):
    if not r or r["rate"] is None:
        return "–"
    lo, hi = r["ci95"]
    return f"{r['rate']:.0%} ({r['k']}/{r['n']}; KTC95 {lo:.0%}–{hi:.0%})"


def render_md(summary, meta):
    pa = summary["phone_accuracy"]
    lines = [
        "# Kiểm tra bộ chấm phát âm bằng lỗi cài sẵn", "",
        f"Model `{meta['model']}`, chạy lúc {meta['run_at']}. {summary['assessed']}/{summary['recordings']} "
        f"bản thu được chấm, {summary['planted_errors']} lỗi cài.", "",
        "| Chỉ số | Kết quả |", "| --- | --- |",
        f"| Bắt được từ có lỗi cài | {pct(summary['recall_word'])} |",
        f"| Bắt được và nhận đúng âm sai | {pct(summary['recall_sound'])} |",
        f"| Báo nhầm, bản đọc chuẩn | {pct(summary['false_alarm']['clean'])} |",
        f"| Báo nhầm, từ không cài lỗi trong bản lỗi | {pct(summary['false_alarm']['error'])} |",
        f"| phone_accuracy trung bình, chuẩn → lỗi | {pa['clean_mean']} → {pa['error_mean']} |",
        f"| Cặp có bản lỗi thấp hơn bản chuẩn | {pa['error_lower']}/{pa['pairs']} |", "",
        "## Theo loại lỗi", "", "| Lỗi | Bắt được |", "| --- | --- |",
        *[f"| {k} | {pct(v)} |" for k, v in summary["recall_by_error"].items()], "",
        "## Theo người đọc", "", "| Người | Bắt được |", "| --- | --- |",
        *[f"| {k} | {pct(v)} |" for k, v in summary["recall_by_speaker"].items()], "",
        "## Cách đọc kết quả", "",
        "- Báo nhầm ở bản chuẩn gồm cả lỗi thật của người đọc, nên đây là cận trên của tỉ lệ báo nhầm.",
        "- Lỗi bị bỏ sót có thể do người đọc chưa thật sự đọc sai; nghe lại các file trong danh sách dưới.",
        "- Âm chuẩn lấy từ câu mẫu, không qua STT. Trong phiên thật, STT nghe nhầm từ sẽ làm kết quả kém hơn.",
        "- Đây là kiểm tra phát hiện lỗi âm, không phải hiệu chỉnh band PR.", "",
    ]
    if summary["missed"]:
        lines += ["## Lỗi bị bỏ sót", "", "| File | Từ | Lỗi |", "| --- | --- | --- |",
                  *[f"| {m['file']} | {m['word']} | {m['error']} |" for m in summary["missed"]], ""]
    if summary["not_assessed"]:
        lines += ["## Bản thu không chấm được", "",
                  *[f"- {m['file']}: `{m['status']}`" for m in summary["not_assessed"]], ""]
    return "\n".join(lines)


def run(audio_dir, manifest, out_dir=OUT, recognise_fn=None, loader=load_audio, log=print):
    problems = validate(manifest)
    if problems:
        raise SystemExit("Manifest có lỗi:\n- " + "\n- ".join(problems))
    if recognise_fn is None and not pl.capabilities()["configured"]:
        raise SystemExit("Thiếu torch/transformers/cmudict: cài nhóm speaking-pronunciation trong pyproject.toml.")
    recordings, skipped = find_recordings(audio_dir, manifest)
    if not recordings:
        raise SystemExit(f"Không thấy file nào dạng <người>/<mã câu>-clean|error.<đuôi> trong {audio_dir}")
    for s in skipped:
        log(f"bỏ qua (sai tên): {s}")
    sentences = {s["id"]: s for s in manifest["sentences"]}
    rows = []
    for i, rec in enumerate(recordings, 1):
        sentence = sentences[rec["sentence"]]
        words = [{"word": w, "start": None, "end": None} for w in sentence["text"].split()]
        try:
            report = pl.assess_audio(loader(rec["path"]), words, recognise_fn=recognise_fn)
        except Exception as exc:  # file hỏng không làm dừng cả lượt
            report = {"status": f"decode_error: {exc}"}
        row = score_recording(report, sentence, rec["variant"])
        row.update(file=str(Path(rec["path"]).relative_to(audio_dir)), speaker=rec["speaker"],
                   sentence=rec["sentence"], variant=rec["variant"])
        rows.append(row)
        hit = sum(p["detected"] for p in row["planted"])
        log(f"[{i}/{len(recordings)}] {row['file']}: {row['status']}, PA={row['phone_accuracy']}, "
            f"bắt {hit}/{len(row['planted'])}, báo nhầm {len(row['false_alarms'])}")
    summary = aggregate(rows)
    meta = {"model": pl.MODEL_NAME, "run_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "manifest_version": manifest.get("version"), "audio_dir": str(audio_dir)}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(json.dumps({"meta": meta, "summary": summary, "recordings": rows},
                                                    ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "report.md").write_text(render_md(summary, meta), encoding="utf-8")
    return summary, out_dir


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", default=str(MANIFEST))
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("script", help="in phiếu thu âm (markdown)")
    sub.add_parser("check", help="kiểm tra manifest với CMUdict")
    r = sub.add_parser("run", help="chấm các bản thu và ghi báo cáo")
    r.add_argument("--audio", required=True)
    r.add_argument("--out", default=str(OUT))
    args = parser.parse_args(argv)
    manifest = load_manifest(args.manifest)
    if args.cmd == "script":
        print(recording_sheet(manifest))
    elif args.cmd == "check":
        problems = validate(manifest)
        print("\n".join(problems) if problems else f"OK: {len(manifest['sentences'])} câu, "
              f"{sum(len(s['errors']) for s in manifest['sentences'])} lỗi cài")
        return 1 if problems else 0
    else:
        summary, out_dir = run(Path(args.audio), manifest, args.out)
        print(f"\nBắt được từ có lỗi: {pct(summary['recall_word'])}")
        print(f"Báo nhầm (bản chuẩn): {pct(summary['false_alarm']['clean'])}")
        print(f"Báo cáo: {out_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
