"""Free on-device pronunciation scoring and the PR estimate policy. No model download, no API."""
from copy import deepcopy
import os
import unittest
from unittest.mock import patch

import numpy as np

from ielts_agent.modules.speaking import pronunciation_local as pl
from ielts_agent.modules.speaking.assessment import PR_ESTIMATE_CEILING, pr_policy, validate_assessment
from ielts_agent.modules.speaking.grading import grade_session

LEXICON = {
    "i": [["AY1"]], "think": [["TH", "IH1", "NG", "K"]], "the": [["DH", "AH0"], ["DH", "IY0"]],
    "car": [["K", "AA1", "R"]], "is": [["IH1", "Z"]], "better": [["B", "EH1", "T", "ER0"]],
    "red": [["R", "EH1", "D"]], "and": [["AH0", "N", "D"], ["AE1", "N", "D"]], "fast": [["F", "AE1", "S", "T"]],
    "very": [["V", "EH1", "R", "IY0"]],
}
SENTENCE = "I think the car is better red and very fast"


def words(text=SENTENCE):
    return [{"word": w, "start": None, "end": None} for w in text.split()]


def said(*phones):
    return [(p, i * 0.1) for i, p in enumerate(phones)]


CLEAN = said("aɪ", "θ", "ɪ", "ŋ", "k", "ð", "ə", "k", "ɑː", "ɹ", "ɪ", "z", "b", "ɛ", "t", "ɚ",
             "ɹ", "ɛ", "d", "æ", "n", "d", "v", "ɛ", "ɹ", "i", "f", "æ", "s", "t")


class MeasurementTests(unittest.TestCase):
    def score(self, tokens, text=SENTENCE):
        return pl.assess_words(words(text), tokens, 0.9, lexicon=LEXICON)

    def test_clean_reading_scores_perfectly(self):
        result = self.score(CLEAN)
        self.assertEqual(result["status"], "assessed")
        self.assertEqual(result["scores"]["phone_accuracy"], 1.0)
        self.assertEqual(result["mispronounced_words"], [])

    def test_accent_variants_are_not_errors(self):
        # British: no post-vocalic r in "car"; American flap in "better"; reduced "and".
        tokens = said("aɪ", "θ", "ɪ", "ŋ", "k", "ð", "ə", "k", "ɑː", "ɪ", "z", "b", "ɛ", "ɾ", "ə",
                      "ɹ", "ɛ", "d", "ə", "n", "d", "v", "ɛ", "ɹ", "i", "f", "æ", "s", "t")
        result = self.score(tokens)
        self.assertEqual(result["scores"]["phone_accuracy"], 1.0)

    def test_th_stopping_and_dropped_final_consonants_are_found(self):
        tokens = said("aɪ", "t", "ɪ", "ŋ", "k", "d", "ə", "k", "ɑː", "ɹ", "ɪ", "b", "ɛ", "t", "ɚ",
                      "ɹ", "ɛ", "æ", "n", "v", "ɛ", "ɹ", "i", "f", "æ", "s")
        result = self.score(tokens)
        errors = {(s["expected"], s["heard"]) for s in result["substitutions"]}
        self.assertIn(("θ", "t"), errors)
        self.assertIn(("ð", "d"), errors)
        self.assertGreaterEqual(result["final_consonants"]["deleted"], 3)  # is, red, and/fast
        self.assertLess(result["scores"]["final_consonant_retention"], 1.0)
        self.assertIn("think", {m["word"] for m in result["mispronounced_words"]})

    def test_unknown_words_are_skipped_and_short_answers_are_insufficient(self):
        result = self.score(CLEAN, SENTENCE + " Ngô Gia Tự")
        self.assertLess(result["coverage"], 1.0)
        self.assertEqual(result["words_scored"], 10)
        short = pl.assess_words(words("I think the car"), CLEAN[:9], lexicon=LEXICON)
        self.assertEqual(short["status"], "insufficient_evidence")

    def test_audio_entry_point_never_raises(self):
        def broken(_):
            raise RuntimeError("model crashed")
        result = pl.assess_audio(np.zeros(16000), words(), recognise_fn=broken)
        self.assertEqual(result["status"], "unavailable")
        self.assertIsNone(result["ielts_band"])
        self.assertEqual(pl.assess_audio(np.zeros(16000), [], recognise_fn=broken)["status"], "no_speech")

    def test_summary_is_compact_for_the_grader(self):
        with patch.object(pl, "pronouncing_dictionary", return_value=LEXICON):
            report = pl.assess_audio(np.zeros(16000), words(), recognise_fn=lambda _: (CLEAN, 0.9))
        view = pl.summary(report)
        self.assertEqual(view["phone_accuracy"], 1.0)
        self.assertIn("unclear_words", view)
        self.assertIsNone(pl.summary({"status": "no_speech"}))


TEXT = "I think the car is better red and very fast"
CORPUS = [{"chunk_id": f"{c}-{b}", "criterion": c, "band": b, "test_part": "speaking", "version": "test",
           "text": f"{c} descriptor band {b}"} for c in ("FC", "LR", "GRA", "PR") for b in range(10)]


def measured(status="assessed"):
    return {"pronunciation": {"status": status, "provider": "local_phoneme", "score_scale": "0–1",
                              "scores": {"phone_accuracy": 0.8}, "coverage": 1.0,
                              "substitutions": [], "mispronounced_words": [{"word": "think", "expected": "θ ɪ ŋ k", "heard": "t ɪ ŋ"}]}}


def answers(measured_count=2):
    return [{"answer_id": str(i), "turn_id": f"t{i}", "transcript_ref": f"ref{i}", "transcript": TEXT,
             "analysis": measured() if i < measured_count else {}, "flags": [], "duration_s": 5.0,
             "question": {"part": "part1", "text": "Tell me about cars."}} for i in range(2)]


def final(pr_band=6, bands=6):
    rows = [{"criterion": c, "status": "assessed", "band": bands, "comment": "Supported.",
             "descriptor_refs": [f"{c}-{bands}"], "evidence": [{"answer_id": "0", "quote": "I think the car"}]}
            for c in ("FC", "LR", "GRA")]
    rows.append({"criterion": "PR", "status": "assessed", "band": pr_band, "comment": "Uncalibrated estimate.",
                 "descriptor_refs": [f"PR-{int(pr_band)}"], "evidence": [{"answer_id": "0", "quote": "I think"}]})
    return {"criteria": rows, "flags": [],
            "corrections": [{"answer_id": str(i), "upgraded_answer": "I believe cars are better.", "vocabulary": ["vehicle"]}
                            for i in range(2)]}


class PolicyTests(unittest.TestCase):
    def test_estimate_needs_voice_and_half_the_answers_measured(self):
        self.assertEqual(pr_policy({"mode": "voice"}, answers(1)), "estimate")
        self.assertEqual(pr_policy({"mode": "voice"}, answers(0)), "not_assessed")
        self.assertEqual(pr_policy({"mode": "text"}, answers(2)), "not_assessed")

    def validate(self, result, measured_count=2):
        listed = {a["answer_id"]: a for a in answers(measured_count)}
        from ielts_agent.modules.speaking.assessment import resolve_evidence
        resolve_evidence(result, {"mode": "voice"}, listed)
        return validate_assessment(result, {"mode": "voice"}, listed, CORPUS)

    def test_validator_accepts_a_measured_estimate_and_enforces_the_ceiling(self):
        self.assertEqual(self.validate(final(6)), [])
        self.assertTrue(any("cannot exceed" in e for e in self.validate(final(8))))
        self.assertEqual(PR_ESTIMATE_CEILING, 7.0)

    def test_pr_evidence_must_come_from_a_measured_answer(self):
        result = final(6)
        result["criteria"][3]["evidence"] = [{"answer_id": "1", "quote": "I think"}]
        self.assertTrue(any("pronunciation measurements" in e for e in self.validate(result, measured_count=1)))

    def test_without_measurements_pr_must_stay_unassessed(self):
        self.assertTrue(any("not_assessed" in e for e in self.validate(final(6), measured_count=0)))


class GradingTests(unittest.TestCase):
    def grade(self, measured_count, pr_bands=(6, 6)):
        requests = []

        def caller(request):
            requests.append(deepcopy(request))
            if request.get("_agent_final"):
                return final(pr_bands[0] if request["grader_role"] == "A" else pr_bands[1])
            wanted = request["criteria_to_grade"]
            return {"action": "tools", "assessment": None, "tool_calls": [
                {"name": "get_transcript_evidence", "arguments": {"criteria": [], "answer_ids": ["0", "1"]}},
                {"name": "retrieve_descriptors", "arguments": {"criteria": wanted, "answer_ids": []}}]}
        with patch.dict(os.environ, {"SPEAKING_GRADER_MODEL": "a", "SPEAKING_GRADER_MODEL_B": "b"}), \
             patch("ielts_agent.modules.speaking.grading.capabilities", return_value={"grading_ready": True}), \
             patch("ielts_agent.modules.speaking.grading.load_descriptors", return_value=CORPUS):
            result = grade_session({"session_id": "s", "mode": "voice", "turns": []}, answers(measured_count), agent_caller=caller)
        return result, requests

    def test_voice_session_with_measurements_gets_an_estimated_pr_and_overall(self):
        result, requests = self.grade(2)
        assessment = result["assessment"]
        self.assertEqual(requests[0]["pronunciation_policy"], "estimate")
        self.assertIn("PR", requests[0]["criteria_to_grade"])
        pr = next(r for r in assessment["criteria"] if r["criterion"] == "PR")
        self.assertEqual(pr["band"], 6)
        self.assertEqual(pr["source"], "ai_estimate_uncalibrated")
        self.assertEqual(assessment["overall_band"], 6)
        self.assertIn("ước lượng", assessment["limitations"])

    def test_pr_disagreement_sends_the_session_to_a_teacher(self):
        result, _ = self.grade(2, pr_bands=(4, 6))
        self.assertEqual(result["assessment"]["status"], "pending_teacher")

    def test_without_measurements_voice_grading_is_unchanged(self):
        def caller(request):
            if request.get("_agent_final"):
                body = final(6)
                body["criteria"][3] = {"criterion": "PR", "status": "not_assessed", "band": None,
                                       "comment": "No measurements.", "descriptor_refs": [], "evidence": []}
                return body
            return {"action": "tools", "assessment": None, "tool_calls": [
                {"name": "get_transcript_evidence", "arguments": {"criteria": [], "answer_ids": ["0", "1"]}},
                {"name": "retrieve_descriptors", "arguments": {"criteria": request["criteria_to_grade"], "answer_ids": []}}]}
        with patch.dict(os.environ, {"SPEAKING_GRADER_MODEL": "a", "SPEAKING_GRADER_MODEL_B": "b"}), \
             patch("ielts_agent.modules.speaking.grading.capabilities", return_value={"grading_ready": True}), \
             patch("ielts_agent.modules.speaking.grading.load_descriptors", return_value=CORPUS):
            result = grade_session({"session_id": "s", "mode": "voice", "turns": []}, answers(0), agent_caller=caller)
        self.assertEqual(result["assessment"]["pronunciation_policy"], "not_assessed")
        self.assertIsNone(result["assessment"]["overall_band"])


if __name__ == "__main__":
    unittest.main()
