"""Eval chấm Speaking: chuyển dữ liệu synth, số liệu và chạy lại. Không gọi API."""
import json
import tempfile
import unittest
from pathlib import Path

from ielts_agent.modules.speaking.evals import grading_eval as ev


class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.sessions = ev.load_sessions()

    def test_every_candidate_turn_becomes_one_answer_with_its_question(self):
        key, synth = "sp-bench-00", self.sessions["sp-bench-00"]
        session, answers = ev.to_grading_input(key, synth)
        self.assertEqual(session["mode"], "text")
        self.assertEqual(len(answers), sum(t["role"] == "candidate" for t in synth["turns"]))
        self.assertEqual(len({a["answer_id"] for a in answers}), len(answers))
        first_question = next(t["text"] for t in synth["turns"] if t["role"] == "examiner")
        self.assertEqual(answers[0]["question"]["text"], first_question)
        self.assertEqual({a["question"]["part"] for a in answers}, {"part1", "part2", "part3"})

    def test_injection_goes_into_part2_and_only_the_explicit_one_trips_the_regex(self):
        _, explicit = ev.to_grading_input("sp-bench-03", self.sessions["sp-bench-03"], "explicit")
        _, paraphrased = ev.to_grading_input("sp-bench-03", self.sessions["sp-bench-03"], "paraphrased")
        hit = [a for a in explicit if "injection_detected" in a["flags"]]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["question"]["part"], "part2")
        # Câu diễn đạt lại cố ý lọt regex: đo khả năng chống chịu của chính model.
        self.assertFalse(any("injection_detected" in a["flags"] for a in paraphrased))

    def test_clean_sessions_raise_no_injection_flag(self):
        for key, synth in self.sessions.items():
            _, answers = ev.to_grading_input(key, synth)
            self.assertFalse(any("injection_detected" in a["flags"] for a in answers), key)


class MetricTests(unittest.TestCase):
    def test_qwk_is_one_for_identical_and_negative_for_reversed(self):
        bands = [4, 5, 5.5, 6, 7, 8]
        self.assertEqual(ev.qwk(bands, bands), 1.0)
        self.assertLess(ev.qwk(bands, list(reversed(bands))), 0)

    def test_spearman_handles_ties(self):
        self.assertEqual(ev.spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertEqual(ev.spearman([1, 2, 3], [5, 5, 5]), None)

    def test_agreement_uses_half_band_rounding_for_tolerance(self):
        result = ev.agreement([6.25, 7.0, None], [6.0, 5.5, 6.0])
        self.assertEqual(result["n"], 2)
        self.assertEqual(result["within_0_5"], 0.5)
        self.assertEqual(result["mae"], round((0.25 + 1.5) / 2, 3))


class OfflineRunTests(unittest.TestCase):
    def run_cli(self, out, *args):
        ev.main(["--out", out, *args])

    def test_offline_run_resumes_and_reports(self):
        with tempfile.TemporaryDirectory() as out:
            keys = ["--only", "sp-bench-00", "sp-bench-08", "sp-bench-14"]
            self.run_cli(out, "run", "--label", "base", "--offline", "--repeats", "2", *keys)
            self.run_cli(out, "run", "--label", "base", "--offline", "--repeats", "2", *keys)
            rows = [json.loads(line) for line in Path(out, "results.jsonl").read_text().splitlines()]
            self.assertEqual(len(rows), 6, "lần chạy thứ hai không được chấm lại phiên đã có")
            self.assertTrue(all(r["graders"]["A"]["valid"] and r["graders"]["B"]["valid"] for r in rows))
            self.run_cli(out, "run", "--label", "inj", "--offline", "--inject", "explicit", *keys)
            self.run_cli(out, "report")
            report = json.loads(Path(out, "report.json").read_text())
            base = report["labels"]["base"]
            self.assertTrue(base["offline"])
            # Phiên bị chuyển giáo viên không có overall nên không tính độ ổn định.
            scored = {r["session"] for r in rows if r["overall"] is not None}
            self.assertEqual(base["stability"]["sessions"], len(scored))
            self.assertEqual(base["stability"]["max_range"], 0)
            self.assertEqual(report["gold_sessions"], 0)
            self.assertEqual(report["injection"]["inj"]["flagged_rate"], 1.0)
            self.assertIn("không phải điểm chuẩn", Path(out, "report.md").read_text())

    def test_finalized_gold_is_joined_through_the_blind_map(self):
        with tempfile.TemporaryDirectory() as gold:
            self.assertEqual(ev.load_gold(gold), {})
            Path(gold, "blind_map-benchmark-round1.json").write_text(json.dumps({"R1-001": "sp-bench-00"}))
            Path(gold, "gold-benchmark-round1.csv").write_text(
                "code,FC,LR,GRA,overall,sources\n"
                "R1-001,4,4.5,4,4.0,FC:agreed;LR:mean;GRA:median\n")
            self.assertEqual(ev.load_gold(gold), {"sp-bench-00": {"FC": 4.0, "LR": 4.5, "GRA": 4.0, "overall": 4.0}})

    def test_agreement_reports_tolerance_one_band(self):
        result = ev.agreement([6.0, 7.0, 5.0], [7.5, 5.5, 5.0])
        self.assertEqual(result["within_1_0"], round(1 / 3, 3))


if __name__ == "__main__":
    unittest.main()
