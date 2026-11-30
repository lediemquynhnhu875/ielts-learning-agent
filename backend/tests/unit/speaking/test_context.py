"""Token-budgeted examiner context compression."""

from copy import deepcopy
import unittest

from ielts_agent.modules.speaking.context import compress_context, estimate_tokens


def answer(i, words, flags=(), extra=None):
    return {"answer_id": f"a{i}", "part": 1, "question": "Q?", "transcript": " ".join(["word"] * words),
            "flags": list(flags), "stt_confidence": None, "quality": {"issue_codes": []}, **(extra or {})}


DESCRIPTORS = {c: [{"chunk_id": f"{c}-{b}", "criterion": c, "band": b, "text": "descriptor text " * 20}
                   for b in range(10)] for c in ("FC", "LR", "GRA")}


class ContextCompressionTests(unittest.TestCase):
    def test_within_budget_is_unchanged(self):
        answers = [answer(1, 20)]
        out, descriptors, report = compress_context(answers, DESCRIPTORS, budget=100000)
        self.assertIs(out, answers)
        self.assertIs(descriptors, DESCRIPTORS)
        self.assertFalse(report["applied"])
        self.assertEqual(report["tokens_before"], report["tokens_after"])

    def test_lossless_step_runs_first_and_stops_when_it_fits(self):
        answers = [answer(i, 30) for i in range(5)]
        full = estimate_tokens({"answers": answers, "descriptor_context": DESCRIPTORS})
        _, _, report = compress_context(answers, DESCRIPTORS, budget=full - 10)
        self.assertEqual([s["strategy"] for s in report["steps"]], ["drop_empty"])
        self.assertFalse(report["over_budget"])

    def test_injected_answers_are_truncated_but_evidence_never_is(self):
        answers = [answer(1, 200), answer(2, 200, ["injection_detected"])]
        out, _, report = compress_context(answers, DESCRIPTORS, budget=600)
        self.assertEqual(out[0]["transcript"], answers[0]["transcript"])
        self.assertTrue(out[1]["transcript_truncated"])
        self.assertTrue(out[1]["transcript"].endswith("…[truncated]"))
        self.assertIn("truncate_injected", [s["strategy"] for s in report["steps"]])

    def test_floor_bands_dropped_only_for_long_sessions(self):
        long_out = compress_context([answer(1, 200)], DESCRIPTORS, budget=600)[1]
        self.assertEqual(sorted({d["band"] for d in long_out["FC"]}), list(range(3, 10)))
        short_out = compress_context([answer(1, 40)], DESCRIPTORS, budget=600)[1]
        self.assertEqual(sorted({d["band"] for d in short_out["FC"]}), list(range(10)))

    def test_inputs_are_not_mutated_and_report_is_honest(self):
        answers = [answer(1, 200, ["injection_detected"])]
        before = deepcopy((answers, DESCRIPTORS))
        out, descriptors, report = compress_context(answers, DESCRIPTORS, budget=50)
        self.assertEqual((answers, DESCRIPTORS), before)
        self.assertTrue(report["over_budget"])
        self.assertEqual(report["tokens_after"], estimate_tokens({"answers": out, "descriptor_context": descriptors}))
        self.assertLess(report["tokens_after"], report["tokens_before"])


if __name__ == "__main__":
    unittest.main()
