"""Free, on-device pronunciation measurement for unscripted Speaking answers.

Method: a wav2vec2 phoneme recogniser (facebook/wav2vec2-lv-60-espeak-cv-ft,
Apache-2.0) transcribes what was *said* as phones; CMUdict gives the phones the
STT words *should* have; a weighted alignment of the two finds substituted and
dropped sounds.

What it measures: segmental accuracy (individual sounds, dropped final
consonants). What it does not: word stress, intonation, rhythm or chunking. The
numbers are measurements for a grader to weigh, never an IELTS band.

The reference is the STT transcript, so a sound the STT "heard through" counts
against the intended word, while a word the STT misheard as another word is
scored against the wrong reference. Both are listed in `limitations`.
"""

from __future__ import annotations

from collections import Counter
import math
import os
import re
import threading

MODEL_NAME = os.environ.get("SPEAKING_PHONEME_MODEL") or "facebook/wav2vec2-lv-60-espeak-cv-ft"
SAMPLE_RATE = 16000
FRAME_SECONDS = 0.02           # wav2vec2 emits one frame per 320 samples
CHUNK_SECONDS = 15.0           # attention memory grows with the square of length
CONTEXT_SECONDS = 1.0          # overlap on each side, dropped after decoding
MIN_SCORED_WORDS = 8

# ARPAbet (CMUdict) -> coarse IPA shared with the recogniser's espeak output.
ARPABET = {
    "AA": "ɑ", "AE": "æ", "AH": "ʌ", "AO": "ɔ", "AW": "aʊ", "AY": "aɪ", "EH": "ɛ", "ER": "ɚ", "EY": "eɪ",
    "IH": "ɪ", "IY": "i", "OW": "oʊ", "OY": "ɔɪ", "UH": "ʊ", "UW": "u",
    "B": "b", "CH": "tʃ", "D": "d", "DH": "ð", "F": "f", "G": "ɡ", "HH": "h", "JH": "dʒ", "K": "k", "L": "l",
    "M": "m", "N": "n", "NG": "ŋ", "P": "p", "R": "ɹ", "S": "s", "SH": "ʃ", "T": "t", "TH": "θ", "V": "v",
    "W": "w", "Y": "j", "Z": "z", "ZH": "ʒ",
}
VOWELS = {"ɑ", "æ", "ʌ", "ə", "ɔ", "aʊ", "aɪ", "ɛ", "ɚ", "eɪ", "ɪ", "i", "oʊ", "ɔɪ", "ʊ", "u", "o", "e", "a"}

# Recogniser tokens allowed while decoding: the English espeak inventory plus a
# few monophthongs Vietnamese learners commonly use for English diphthongs.
ENGLISH_TOKENS = {
    "n", "s", "t", "ə", "l", "i", "iː", "k", "d", "m", "ɛ", "ɾ", "ɪ", "p", "z", "ð", "f", "j", "v", "b", "ɹ",
    "r", "ʊ", "w", "ʌ", "u", "uː", "ɡ", "æ", "aɪ", "ʃ", "h", "ɔ", "ɔː", "ɑ", "ɑː", "ŋ", "ɚ", "eɪ", "oʊ", "ᵻ",
    "θ", "aʊ", "ɜ", "ɜː", "dʒ", "əl", "ʒ", "tʃ", "ɑːɹ", "ɔːɹ", "oːɹ", "ɛɹ", "ɪɹ", "ʊɹ", "ɐ", "ɔɪ", "aɪɚ",
    "aɪə", "iə", "ʔ", "o", "e", "a",
}
SPLIT = {"ɑɹ": ("ɑ", "ɹ"), "ɔɹ": ("ɔ", "ɹ"), "oɹ": ("ɔ", "ɹ"), "ɛɹ": ("ɛ", "ɹ"), "ɪɹ": ("ɪ", "ɹ"),
         "ʊɹ": ("ʊ", "ɹ"), "əl": ("ə", "l"), "aɪɚ": ("aɪ", "ɚ"), "aɪə": ("aɪ", "ə"), "iə": ("ɪ", "ə")}
RENAME = {"ɜ": "ɚ", "r": "ɹ", "ɐ": "ə", "ᵻ": "ɪ"}

LIMITATIONS = [
    "Đo độ chính xác từng âm (âm bị thay, âm cuối bị nuốt); không đo trọng âm, ngữ điệu hay nhịp.",
    "Âm chuẩn suy từ transcript STT: từ STT nghe nhầm thành từ khác sẽ bị so với sai từ.",
    "Từ không có trong CMUdict (tên riêng, số, tiếng Việt) bị bỏ qua, xem coverage.",
    "Chấp nhận giọng Anh-Anh và Anh-Mỹ: không phạt bỏ âm r sau nguyên âm, t/d đọc lướt, nguyên âm không nhấn đọc thành ə.",
    "Số đo chưa hiệu chỉnh theo giáo viên; không phải band IELTS.",
]

_LOCK = threading.Lock()
_STATE = {}


def capabilities():
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
        import cmudict  # noqa: F401
        installed = True
    except ImportError:
        installed = False
    return {"provider": "local_phoneme", "model": MODEL_NAME, "configured": installed, "on_device": True,
            "requires_audio_consent": False, "measures": ["segmental_accuracy", "final_consonants"],
            "not_measured": ["word_stress", "intonation", "rhythm"], "ielts_band_available": False}


# ---------- reference phones ----------

def pronouncing_dictionary():
    if "dict" not in _STATE:
        import cmudict
        _STATE["dict"] = cmudict.dict()
    return _STATE["dict"]


def normalise_word(word):
    word = word.lower().replace("’", "'")
    return re.sub(r"^[^a-z']+|[^a-z']+$", "", word)


def reference_variants(word, lexicon):
    """All CMUdict pronunciations of a word as (phone, stress) pairs, or [] if unknown."""
    variants = []
    for entry in lexicon.get(word, []):
        phones = []
        for symbol in entry:
            base, stress = symbol.rstrip("012"), symbol[len(symbol.rstrip("012")):]
            phone = ARPABET[base]
            if base == "AH" and stress == "0":
                phone = "ə"
            phones.append((phone, int(stress) if stress else None))
        variants.append(phones)
    return variants


# ---------- recognised phones ----------

def normalise_hypothesis(tokens):
    """Recogniser tokens -> coarse phones, keeping each phone's time."""
    out = []
    for token, time in tokens:
        token = token.replace("ː", "")
        for part in SPLIT.get(token, (token,)):
            out.append((RENAME.get(part, part), time))
    return out


def load_model():
    with _LOCK:
        if "model" not in _STATE:
            import torch
            from transformers import AutoModelForCTC, Wav2Vec2FeatureExtractor
            import json
            from huggingface_hub import hf_hub_download

            # The checkpoint's tokenizer class needs the phonemizer/espeak stack only
            # to *encode* text; decoding needs nothing but the id -> token table.
            vocab = json.loads(open(hf_hub_download(MODEL_NAME, "vocab.json"), encoding="utf-8").read())
            id_to_token = {i: t for t, i in vocab.items()}
            device = "mps" if torch.backends.mps.is_available() else "cpu"
            model = AutoModelForCTC.from_pretrained(MODEL_NAME).to(device).eval()
            allowed = torch.full((len(id_to_token),), float("-inf"))
            for i, token in id_to_token.items():
                if token in ENGLISH_TOKENS or token == "<pad>":
                    allowed[i] = 0.0
            _STATE.update(model=model, extractor=Wav2Vec2FeatureExtractor.from_pretrained(MODEL_NAME),
                          id_to_token=id_to_token, blank=vocab["<pad>"], mask=allowed.to(device), device=device)
    return _STATE


def recognise(samples):
    """Greedy CTC over English phones -> ([(token, time_s)], mean confidence)."""
    import numpy as np
    import torch

    state = load_model()
    total = len(samples) / SAMPLE_RATE
    tokens, confidences, previous = [], [], None
    start = 0.0
    while start < total:
        end = min(total, start + CHUNK_SECONDS)
        lo, hi = max(0.0, start - CONTEXT_SECONDS), min(total, end + CONTEXT_SECONDS)
        clip = np.asarray(samples[int(lo * SAMPLE_RATE):int(hi * SAMPLE_RATE)], dtype="float32")
        if len(clip) < 400:
            break
        inputs = state["extractor"](clip, sampling_rate=SAMPLE_RATE, return_tensors="pt")
        with torch.no_grad():
            logits = state["model"](inputs.input_values.to(state["device"])).logits[0] + state["mask"]
        probs = torch.softmax(logits, dim=-1)
        best = probs.argmax(dim=-1).cpu().tolist()
        peak = probs.max(dim=-1).values.cpu().tolist()
        for frame, (index, p) in enumerate(zip(best, peak)):
            time = lo + frame * FRAME_SECONDS
            if not start <= time < end:
                continue
            if index != state["blank"] and index != previous:
                tokens.append((state["id_to_token"][index], round(time, 2)))
                confidences.append(p)
            previous = index
        start = end
    return tokens, (sum(confidences) / len(confidences) if confidences else None)


# ---------- alignment ----------

def substitution_cost(ref, stress, hyp):
    if ref == hyp:
        return 0.0
    if hyp == "ɾ" and ref in ("t", "d"):
        return 0.0                                   # flapped t/d
    if hyp == "ʔ" and ref == "t":
        return 0.0                                   # glottal t
    if ref in VOWELS and stress == 0 and hyp in ("ə", "ɪ"):
        return 0.0                                   # reduced unstressed vowel
    pair = {ref, hyp}
    if pair in ({"ʌ", "ə"}, {"ɑ", "ɔ"}, {"ɚ", "ə"}, {"i", "ɪ"} if stress == 0 else set()):
        return 0.0                                   # accent variants, not errors
    if pair in ({"oʊ", "o"}, {"eɪ", "e"}):
        return 0.5                                   # monophthong for diphthong: minor
    if ref in VOWELS and stress == 0 and hyp in VOWELS:
        return 0.5                                   # strong form of a weak syllable ("and" as /ænd/)
    return 1.0


def deletion_cost(ref, next_ref):
    if ref == "ɹ" and (next_ref is None or next_ref not in VOWELS):
        return 0.0                                   # non-rhotic accents drop post-vocalic r
    return 1.0


def insertion_cost(hyp):
    return 0.0 if hyp == "ʔ" else 1.0


def align(ref, hyp):
    """Weighted Levenshtein with backtrace.

    ref: [(phone, stress, word_index)], hyp: [(phone, time)].
    Returns ops [(kind, ref_index | None, hyp_index | None, cost)].
    """
    n, m = len(ref), len(hyp)
    next_ref = [ref[i + 1][0] if i + 1 < n and ref[i + 1][2] == ref[i][2] else None for i in range(n)]
    dist = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dist[i][0] = dist[i - 1][0] + deletion_cost(ref[i - 1][0], next_ref[i - 1])
    for j in range(1, m + 1):
        dist[0][j] = dist[0][j - 1] + insertion_cost(hyp[j - 1][0])
    for i in range(1, n + 1):
        r, s = ref[i - 1][0], ref[i - 1][1]
        row, above = dist[i], dist[i - 1]
        d_cost = deletion_cost(r, next_ref[i - 1])
        for j in range(1, m + 1):
            row[j] = min(above[j - 1] + substitution_cost(r, s, hyp[j - 1][0]),
                         above[j] + d_cost,
                         row[j - 1] + insertion_cost(hyp[j - 1][0]))
    ops, i, j = [], n, m
    while i or j:
        if i and j:
            sub = substitution_cost(ref[i - 1][0], ref[i - 1][1], hyp[j - 1][0])
            if math.isclose(dist[i][j], dist[i - 1][j - 1] + sub):
                ops.append(("match" if sub == 0 else "sub", i - 1, j - 1, sub))
                i, j = i - 1, j - 1
                continue
        if i and math.isclose(dist[i][j], dist[i - 1][j] + deletion_cost(ref[i - 1][0], next_ref[i - 1])):
            ops.append(("del", i - 1, None, deletion_cost(ref[i - 1][0], next_ref[i - 1])))
            i -= 1
            continue
        ops.append(("ins", None, j - 1, insertion_cost(hyp[j - 1][0])))
        j -= 1
    return ops[::-1]


def word_spans(ops, ref):
    """Recognised phones aligned to each reference word (insertions go to the word before)."""
    spans, last = {}, None
    for _, ri, hi, _ in ops:
        if ri is not None:
            last = ref[ri][2]
        if hi is not None and last is not None:
            spans.setdefault(last, []).append(hi)
    return spans


def choose_variants(entries, hyp):
    """Two-pass choice of each word's CMUdict pronunciation.

    Pass 1 aligns with every word's first variant to see which phones the learner
    actually produced for it; pass 2 keeps, per word, the variant closest to those
    phones. A strong form ("and" as /aend/) is then matched to its own entry
    instead of being scored as an error against the weak form.
    """
    ref = [(p, s, w) for w, variants in enumerate(entries) for p, s in variants[0]]
    spans = word_spans(align(ref, hyp), ref)
    chosen = []
    for w, variants in enumerate(entries):
        said = [hyp[i] for i in spans.get(w, [])]
        chosen.append(min(variants, key=lambda v: sum(op[3] for op in align([(p, s, 0) for p, s in v], said)))
                      if len(variants) > 1 else variants[0])
    return chosen


# ---------- assessment ----------

def assess_words(words, hyp_tokens, confidence=None, lexicon=None):
    """Score recognised phones against the STT words. Pure function, no model."""
    lexicon = lexicon if lexicon is not None else pronouncing_dictionary()
    hyp = normalise_hypothesis(hyp_tokens)
    entries, scored = [], []
    total_words = 0
    for word in words:
        for piece in re.split(r"[-–/]", word["word"]):
            text = normalise_word(piece)
            if not text:
                continue
            total_words += 1
            variants = reference_variants(text, lexicon)
            if not variants:
                continue
            entries.append(variants)
            scored.append({"word": piece.strip(), "start_s": word.get("start"), "end_s": word.get("end")})
    base = {"words_total": total_words, "words_scored": len(scored),
            "coverage": round(len(scored) / total_words, 3) if total_words else 0.0}
    if len(scored) < MIN_SCORED_WORDS or not hyp:
        return {**base, "status": "insufficient_evidence" if hyp else "no_speech", "scores": {}}

    ref = []
    for index, variant in enumerate(choose_variants(entries, hyp)):
        scored[index]["expected"] = [p for p, _ in variant]
        ref += [(p, s, index) for p, s in variant]
    ops = align(ref, hyp)
    heard = [[] for _ in scored]
    errors = [0.0 for _ in scored]
    subs, final_total, final_deleted = Counter(), 0, 0
    examples = {}
    last_word = None
    for kind, ri, hi, cost in ops:
        if ri is not None:
            last_word = ref[ri][2]
        owner = ref[ri][2] if ri is not None else last_word
        if hi is not None and owner is not None:
            heard[owner].append(hyp[hi][0])
        if ri is None:
            continue
        w = ref[ri][2]
        errors[w] += cost
        if kind == "sub" and cost >= 1:
            pair = (ref[ri][0], hyp[hi][0])
            subs[pair] += 1
            examples.setdefault(pair, scored[w]["word"])
        if kind == "del" and cost >= 1:
            subs[(ref[ri][0], "∅")] += 1
            examples.setdefault((ref[ri][0], "∅"), scored[w]["word"])
    # Word-final consonants: the sound most often dropped by Vietnamese speakers.
    for w, item in enumerate(scored):
        if item["expected"] and item["expected"][-1] not in VOWELS and item["expected"][-1] != "ɹ":
            final_total += 1
    seen_last = {}
    for kind, ri, _, cost in ops:
        if ri is not None:
            seen_last[ri] = (kind, cost)
    for w, item in enumerate(scored):
        idx = [i for i, r in enumerate(ref) if r[2] == w]
        if idx and item["expected"][-1] not in VOWELS and item["expected"][-1] != "ɹ":
            kind, cost = seen_last.get(idx[-1], ("match", 0))
            final_deleted += kind == "del" and cost >= 1

    n_ref = len(ref)
    sub_del = sum(op[3] for op in ops if op[1] is not None)
    ins = sum(op[3] for op in ops if op[1] is None)
    mis = []
    for w, item in enumerate(scored):
        if errors[w] >= 1:                    # at least one sound fully wrong or missing
            mis.append({"word": item["word"], "start_s": item["start_s"], "end_s": item["end_s"],
                        "expected": " ".join(item["expected"]), "heard": " ".join(heard[w]) or "∅",
                        "errors": round(errors[w], 1)})
    return {
        **base, "status": "assessed",
        "scores": {"phone_accuracy": round(max(0.0, 1 - sub_del / n_ref), 3),
                   "phone_error_rate": round((sub_del + ins) / n_ref, 3),
                   "word_accuracy": round(1 - len(mis) / len(scored), 3),
                   "final_consonant_retention": round(1 - final_deleted / final_total, 3) if final_total else None,
                   "acoustic_confidence": round(confidence, 3) if confidence is not None else None},
        "final_consonants": {"total": final_total, "deleted": int(final_deleted)},
        "substitutions": [{"expected": a, "heard": b, "count": c, "example": examples[(a, b)]}
                          for (a, b), c in subs.most_common(8)],
        "mispronounced_words": sorted(mis, key=lambda m: -m["errors"])[:15],
    }


def assess_audio(samples, words, recognise_fn=None):
    """Run the recogniser on one answer. Never raises: STT results stay usable."""
    result = {"provider": "local_phoneme", "model": MODEL_NAME, "status": "not_configured",
              "method": "wav2vec2 phoneme CTC vs CMUdict, unscripted (reference = STT words)",
              "score_scale": "0–1", "ielts_band": None, "calibration_status": "not_calibrated",
              "on_device": True, "scores": {}, "limitations": LIMITATIONS}
    if recognise_fn is None and not capabilities()["configured"]:
        return result
    if not words:
        return {**result, "status": "no_speech"}
    try:
        tokens, confidence = (recognise_fn or recognise)(samples)
        return {**result, **assess_words(words, tokens, confidence)}
    except Exception:
        return {**result, "status": "unavailable"}


def summary(pronunciation):
    """Compact view for the grader prompt: numbers and a few concrete examples."""
    if not pronunciation or pronunciation.get("status") != "assessed":
        return None
    out = {"provider": pronunciation.get("provider"), "scale": pronunciation.get("score_scale")}
    if pronunciation.get("provider") == "local_phoneme":
        out.update(pronunciation["scores"])
        out["coverage"] = pronunciation.get("coverage")
        out["frequent_sound_errors"] = [f"/{s['expected']}/→/{s['heard']}/ ×{s['count']} (e.g. {s['example']})"
                                        for s in pronunciation.get("substitutions", [])[:4]]
        out["unclear_words"] = [f"{m['word']} (/{m['expected']}/ heard /{m['heard']}/)"
                                for m in pronunciation.get("mispronounced_words", [])[:6]]
    else:
        out.update({k: v for k, v in (pronunciation.get("scores") or {}).items() if v is not None})
    return out
