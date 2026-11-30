"""Kiểm tra lỗi cài sẵn: manifest, ghép file, chấm và tổng hợp. Không tải model."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ielts_agent.modules.speaking import pronunciation_local as pl
from ielts_agent.modules.speaking.evals import planted_errors as pe

LEXICON = {
    "i": [["AY1"]], "think": [["TH", "IH1", "NG", "K"]], "the": [["DH", "AH0"]],
    "car": [["K", "AA1", "R"]], "is": [["IH1", "Z"]], "better": [["B", "EH1", "T", "ER0"]],
    "red": [["R", "EH1", "D"]], "and": [["AE1", "N", "D"]], "fast": [["F", "AE1", "S", "T"]],
    "very": [["V", "EH1", "R", "IY0"]], "lot": [["L", "AA1", "T"], ["L", "AO1", "T"]],
}
MANIFEST = {"version": 1, "sentences": [{
    "id": "s01", "text": "I think the car is better red and very fast.",
    "errors": [{"word": "think", "kind": "sub", "expected": "θ", "said": "t"},
               {"word": "fast", "kind": "drop_final", "expected": "t"}]}]}

CLEAN = ["aɪ", "θ", "ɪ", "ŋ", "k", "ð", "ə", "k", "ɑː", "ɹ", "ɪ", "z", "b", "ɛ", "t", "ɚ",
         "ɹ", "ɛ", "d", "æ", "n", "d", "v", "ɛ", "ɹ", "i", "f", "æ", "s", "t"]
ERROR = ["aɪ", "t", "ɪ", "ŋ", "k", "ð", "ə", "k", "ɑː", "ɹ", "ɪ", "z", "b", "ɛ", "t", "ɚ",
         "ɹ", "ɛ", "d", "æ", "n", "d", "v", "ɛ", "ɹ", "i", "f", "æ", "s"]


def said(phones):
    return [(p, i * 0.1) for i, p in enumerate(phones)], 0.9


class ManifestTests(unittest.TestCase):
    def test_shipped_manifest_is_valid(self):
        try:
            import cmudict  # noqa: F401
        except ImportError:
            self.skipTest("cmudict chưa cài")
        self.assertEqual(pe.validate(pe.load_manifest()), [])

    def test_rejects_accepted_variants_and_repeated_words(self):
        bad = {"sentences": [{"id": "x", "text": "I think the car is better red and very fast lot lot.",
                              "errors": [{"word": "lot", "kind": "sub", "expected": "ɑ", "said": "ɔ"},
                                         {"word": "car", "kind": "drop_final", "expected": "ɹ"},
                                         {"word": "think", "kind": "sub", "expected": "s", "said": "t"}]}]}
        problems = pe.validate(bad, LEXICON)
        self.assertTrue(any("lot" in p and "một lần" in p for p in problems))
        self.assertTrue(any("car" in p and "không bị tính" in p for p in problems))
        self.assertTrue(any("think" in p and "/s/" in p for p in problems))
        bad["sentences"][0]["errors"] = [{"word": "very", "kind": "sub", "expected": "i", "said": "ɪ"}]
        self.assertTrue(any("biến thể" in p for p in pe.validate(bad, LEXICON)))


class RunTests(unittest.TestCase):
    def test_end_to_end_with_fake_recogniser(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("a/s01-clean.wav", "a/s01-error.wav", "a/s99-clean.wav", "a/notes.txt"):
                Path(d, name).parent.mkdir(exist_ok=True)
                Path(d, name).write_bytes(b"")
            recognise = lambda samples: said(ERROR if samples == "error" else CLEAN)
            loader = lambda path: "error" if "error" in path.name else "clean"
            logs = []
            with patch.object(pl, "pronouncing_dictionary", return_value=LEXICON):
                summary, out = pe.run(Path(d), MANIFEST, Path(d, "out"), recognise_fn=recognise,
                                      loader=loader, log=logs.append)
            report = json.loads(Path(out, "report.json").read_text(encoding="utf-8"))
            self.assertTrue(Path(out, "report.md").read_text(encoding="utf-8").startswith("# Kiểm tra"))
        self.assertTrue(any("s99-clean" in line for line in logs), "sai mã câu thì báo bỏ qua")
        self.assertEqual(summary["recordings"], 2)
        self.assertEqual(summary["recall_word"]["rate"], 1.0)
        self.assertEqual(summary["recall_sound"]["k"], 2)
        self.assertEqual(summary["false_alarm"]["clean"]["k"], 0)
        self.assertEqual(summary["false_alarm"]["clean"]["n"], 10)
        self.assertEqual(summary["phone_accuracy"]["error_lower"], 1)
        self.assertEqual({r["variant"] for r in report["recordings"]}, {"clean", "error"})

    def test_missed_errors_and_unassessed_files_are_listed(self):
        row = pe.score_recording({"status": "assessed", "scores": {"phone_accuracy": 1.0}, "words_scored": 10,
                                  "mispronounced_words": [{"word": "Red,", "expected": "ɹ ɛ d", "heard": "ɹ ɛ"}]},
                                 MANIFEST["sentences"][0], "error")
        self.assertEqual([p["detected"] for p in row["planted"]], [False, False])
        self.assertEqual([f["word"] for f in row["false_alarms"]], ["red"])
        rows = [{**row, "file": "a/s01-error.wav", "speaker": "a", "sentence": "s01", "variant": "error"},
                {"status": "no_speech", "file": "a/s01-clean.wav", "speaker": "a", "sentence": "s01",
                 "variant": "clean", "planted": [], "false_alarms": [], "clean_words": 0, "phone_accuracy": None}]
        summary = pe.aggregate(rows)
        self.assertEqual(len(summary["missed"]), 2)
        self.assertEqual(summary["not_assessed"], [{"file": "a/s01-clean.wav", "status": "no_speech"}])
        self.assertEqual(summary["phone_accuracy"]["pairs"], 0)

    def test_wilson_interval(self):
        self.assertEqual(pe.wilson(0, 0), None)
        lo, hi = pe.wilson(18, 24)
        self.assertLess(lo, 0.75)
        self.assertGreater(hi, 0.75)


if __name__ == "__main__":
    unittest.main()
