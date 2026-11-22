"""Quy tắc chốt gold theo docs/manual-grading-guideline.md."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from ielts_agent.agents.speaking.evals import gold

HEADER = "code,FC,LR,GRA,overall,realism_1_5,could_a_learner_have_said_this,notes,rater_name,rated_on,round\n"


def sheet(folder, rater, rows):
    lines = [f"{code},{fc},{lr},{gra},,,,,{rater}-name,2026-11-25,1" for code, fc, lr, gra in rows]
    Path(folder, f"gold_label-benchmark-round1-{rater}.csv").write_text(HEADER + "\n".join(lines) + "\n", encoding="utf-8")


def rows(path):
    with Path(path).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class RoundingTests(unittest.TestCase):
    def test_overall_follows_ielts_rounding(self):
        self.assertEqual(gold.ielts_round(5.25), 5.5)
        self.assertEqual(gold.ielts_round(6.75), 7.0)
        self.assertEqual(gold.ielts_round(6.125), 6.0)
        self.assertEqual(gold.overall([6, 6, 7]), 6.5)


class SheetTests(unittest.TestCase):
    def test_half_bands_missing_rater_and_unrated_rows_are_handled(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "s.csv").write_text(HEADER +
                "A,6,6.5,6,,,,,R,2026-11-25,1\n"
                "B,6,6,6,,,,,,2026-11-25,1\n"
                "C,,,,,,,,,,1\n"
                "D,6,7,6,,,,,R,2026-11-25,1\n", encoding="utf-8")
            scores, errors = gold.read_sheet(Path(d, "s.csv"), gold.SPEAKING_CRITERIA)
        self.assertEqual(set(scores), {"D"}, "C chưa chấm thì bỏ qua; A, B sai thì không dùng")
        self.assertTrue(any("A" in e and "số nguyên" in e for e in errors))
        self.assertTrue(any("B" in e and "rater_name" in e for e in errors))


class AdjudicationTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = self.dir.name
        sheet(d, "R1", [("P1", 6, 6, 6), ("P2", 6, 6, 5), ("P3", 5, 6, 7), ("P4", 4, 4, 4)])
        sheet(d, "R2", [("P1", 6, 6, 6), ("P2", 7, 6, 5), ("P3", 7, 6, 7), ("P4", 6, 5, 5)])

    def tearDown(self):
        self.dir.cleanup()

    def test_only_gaps_of_two_or_whole_paper_gaps_go_to_r3_without_r1_r2_scores(self):
        path, needed, stats = gold.adjudicate(self.dir.name, "benchmark", 1, gold.SPEAKING_CRITERIA)
        listed = rows(path)
        self.assertNotIn("R1", listed[0])
        self.assertNotIn("R2", listed[0])
        pairs = {(r["code"], r["criterion"]) for r in listed}
        # P1 khớp, P2 lệch 1 band -> không cần R3. P3 FC lệch 2 (tổng 6,0 vs 6,5) -> chỉ FC.
        # P4 điểm tổng 4,0 vs 5,5 lệch >= 1,0 -> cả bài.
        self.assertEqual(pairs, {("P3", "FC"), ("P4", "FC"), ("P4", "LR"), ("P4", "GRA")})
        self.assertEqual(stats["papers_to_r3"], 2)
        self.assertEqual(stats["whole_paper_to_r3"], 1)
        self.assertEqual(stats["FC"]["exact"], 0.25)

    def test_finalize_refuses_until_r3_has_scored_then_takes_the_median(self):
        path, _, _ = gold.adjudicate(self.dir.name, "benchmark", 1, gold.SPEAKING_CRITERIA)
        with self.assertRaises(SystemExit):
            gold.finalize(self.dir.name, "benchmark", 1, gold.SPEAKING_CRITERIA)
        filled = [{**r, "R3": {"FC": "6", "LR": "4", "GRA": "5"}[r["criterion"]] if r["code"] == "P4" else "7",
                   "rater_name": "R3-name", "rated_on": "2026-11-27"} for r in rows(path)]
        with Path(path).open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=gold.ADJ_COLUMNS)
            writer.writeheader()
            writer.writerows(filled)
        out, n = gold.finalize(self.dir.name, "benchmark", 1, gold.SPEAKING_CRITERIA)
        result = {r["code"]: r for r in rows(out)}
        self.assertEqual(n, 4)
        self.assertEqual(result["P1"]["sources"], "FC:agreed;LR:agreed;GRA:agreed")
        self.assertEqual(float(result["P2"]["FC"]), 6.5)
        self.assertEqual(float(result["P3"]["FC"]), 7.0)  # trung vị của 5, 7, 7
        self.assertEqual([float(result["P4"][c]) for c in ("FC", "LR", "GRA")], [6.0, 4.0, 5.0])
        self.assertEqual(float(result["P4"]["overall"]), 5.0)


if __name__ == "__main__":
    unittest.main()


class WritingFlagTests(unittest.TestCase):
    HEADER = ("code,task,TR,CC,LR,GRA,overall,off_topic,memorised_or_copied,under_length,"
              "notes,rater_name,rated_on,round\n")

    def write(self, d, rater, rows):
        lines = [f"{code},task2,{b[0]},{b[1]},{b[2]},{b[3]},,{off},{copy},No,,{rater}-name,2026-11-25,1"
                 for code, b, off, copy in rows]
        Path(d, f"gold_label-writing-round1-{rater}.csv").write_text(self.HEADER + "\n".join(lines) + "\n", encoding="utf-8")

    def test_flag_disagreement_sends_whole_paper_to_r3_and_r3_breaks_the_tie(self):
        args = (gold.WRITING_CRITERIA, gold.WRITING_FLAGS)
        with tempfile.TemporaryDirectory() as d:
            self.write(d, "R1", [("W1", (6, 6, 6, 6), "No", "No"), ("W2", (5, 5, 5, 5), "Có", "No")])
            self.write(d, "R2", [("W1", (6, 6, 6, 6), "Không", "No"), ("W2", (5, 5, 5, 5), "No", "No")])
            path, needed, stats = gold.adjudicate(d, "writing", 1, *args)
            self.assertEqual({r["code"] for r in rows(path)}, {"W2"})
            self.assertEqual(len(rows(path)), 6, "4 tiêu chí + 2 cờ")
            self.assertEqual(stats["off_topic"]["exact"], 0.5)
            filled = [{**r, "R3": "Có" if r["criterion"] == "off_topic" else "No" if r["criterion"] in gold.WRITING_FLAGS else "4",
                       "rater_name": "R3-name", "rated_on": "2026-11-27"} for r in rows(path)]
            with Path(path).open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=gold.ADJ_COLUMNS)
                writer.writeheader()
                writer.writerows(filled)
            out, _ = gold.finalize(d, "writing", 1, *args)
            result = {r["code"]: r for r in rows(out)}
        self.assertEqual(result["W1"]["off_topic"], "Không")
        self.assertEqual(result["W2"]["off_topic"], "Có")
        self.assertEqual(result["W2"]["memorised_or_copied"], "Không")
        self.assertEqual(float(result["W2"]["TR"]), 5.0)  # trung vị của 5, 5, 4


class WritingPacketTests(unittest.TestCase):
    def test_packet_hides_design_fields_and_mixes_tasks(self):
        import importlib.util
        root = Path(__file__).resolve().parents[3]
        spec = importlib.util.spec_from_file_location("writing_gold_form", root / "ielts_synth" / "gold_form.py")
        form = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(form)
        with tempfile.TemporaryDirectory() as d:
            prompts = {"task1": [{"task_id": "T1", "task_type": "task1", "instruction": "Summarise the chart.",
                                  "title": "Sales", "units": "units",
                                  "data": {"x_label": "Year", "x": ["2020", "2021"],
                                           "series": [{"name": "A", "values": [1, 2]}]}}],
                       "task2": [{"task_id": "T2", "task_type": "task2", "statement": "Discuss.",
                                  "instruction": "Write at least 250 words."}]}
            Path(d, "prompts.json").write_text(json.dumps(prompts), encoding="utf-8")
            answers = [{"cell_id": f"C{i}", "skill": "writing", "task_type": t, "task_id": "T1" if t == "task1" else "T2",
                        "target_band": 4.0 + i % 3, "model": "secret-model", "learner_profile": {"age": 20},
                        "text": f"essay number {i} " * 40} for i, t in enumerate(["task1", "task2"] * 5)]
            Path(d, "answers.json").write_text("\n".join(json.dumps(a) for a in answers), encoding="utf-8")
            form.main(["--answers", str(Path(d, "answers.json")), "--prompts", str(Path(d, "prompts.json")), "--out", d])
            packet = Path(d, "packet-writing-round1.md").read_text(encoding="utf-8")
            sheet = rows(Path(d, "gold_label-writing-round1-R1.csv"))
            blind = json.loads(Path(d, "blind_map-writing-round1.json").read_text(encoding="utf-8"))
        self.assertEqual(sum(line.startswith("## Bài ") for line in packet.splitlines()), 10)
        self.assertNotIn("secret-model", packet)
        self.assertNotIn("target_band", packet)
        self.assertIn("| Year | A |", packet)
        self.assertEqual(len(sheet), 10)
        self.assertEqual(sorted(blind.values()), sorted(a["cell_id"] for a in answers))
