"""Token-budgeted compression of the examiner context.

The examiner loop re-sends every transcript and descriptor it has read on each
step, and Groq counts prompt plus completion tokens against a per-minute limit.
A long session can therefore be refused outright. Compression runs only when
the estimate exceeds the budget, and it applies strategies in order of how much
they could change a grade. Each strategy keeps what the validator needs:

1. ``drop_empty``: removes null and empty fields. Nothing is lost.
2. ``truncate_injected``: shortens answers flagged ``injection_detected``. The
   validator already refuses them as evidence and sends them to a teacher, so
   the examiner only needs to know they exist.
3. ``drop_floor_bands``: removes band 0-2 descriptors once the learner has
   spoken enough words to be clearly above them. Bands 3-9 stay, so any band
   the examiner can plausibly assign still has its descriptor to cite.

Transcripts that can be evidence are never cut: a quote must match the
learner's exact words, and host code resolves quotes against full answers.
"""

from copy import deepcopy
import json
import os


# Same estimate as grading.call_grader: about 3.4 characters per token.
CHARS_PER_TOKEN = 3.4
DEFAULT_BUDGET_TOKENS = 6000
INJECTED_KEEP_CHARS = 200
FLOOR_BANDS = {0, 1, 2}
# Band 2 descriptors describe isolated words; a session this long is above them.
FLOOR_BAND_MIN_WORDS = 150


def estimate_tokens(value):
    return int(len(json.dumps(value, ensure_ascii=False, separators=(",", ":"))) / CHARS_PER_TOKEN)


def budget_tokens():
    raw = os.environ.get("SPEAKING_CONTEXT_BUDGET_TOKENS")
    try:
        return max(500, int(raw)) if raw else DEFAULT_BUDGET_TOKENS
    except ValueError:
        return DEFAULT_BUDGET_TOKENS


def _drop_empty(value):
    if isinstance(value, dict):
        return {k: _drop_empty(v) for k, v in value.items() if v is not None and v != [] and v != {}}
    if isinstance(value, list):
        return [_drop_empty(v) for v in value]
    return value


def _truncate_injected(answers):
    out = []
    for answer in answers:
        if "injection_detected" in (answer.get("flags") or []) and len(answer.get("transcript") or "") > INJECTED_KEEP_CHARS:
            answer = {**answer, "transcript": answer["transcript"][:INJECTED_KEEP_CHARS] + " …[truncated]",
                      "transcript_truncated": True}
        out.append(answer)
    return out


def _drop_floor_bands(descriptors, word_count):
    if word_count < FLOOR_BAND_MIN_WORDS:
        return descriptors
    return {c: [d for d in rows if d.get("band") not in FLOOR_BANDS] for c, rows in descriptors.items()}


def compress_context(answers, descriptors, budget=None):
    """Return (answers, descriptors, report) fitted to the budget where possible.

    The inputs are never mutated. When the estimate is already within budget
    they are returned unchanged, so ordinary sessions grade exactly as before.
    """
    budget = budget or budget_tokens()
    before = estimate_tokens({"answers": answers, "descriptor_context": descriptors})
    report = {"budget_tokens": budget, "tokens_before": before, "tokens_after": before,
              "applied": False, "steps": [], "over_budget": False}
    if before <= budget:
        return answers, descriptors, report
    word_count = sum(len((a.get("transcript") or "").split()) for a in answers)
    answers, descriptors = deepcopy(answers), deepcopy(descriptors)
    strategies = (
        ("drop_empty", lambda a, d: (_drop_empty(a), _drop_empty(d))),
        ("truncate_injected", lambda a, d: (_truncate_injected(a), d)),
        ("drop_floor_bands", lambda a, d: (a, _drop_floor_bands(d, word_count))),
    )
    current = before
    for name, apply in strategies:
        answers, descriptors = apply(answers, descriptors)
        after = estimate_tokens({"answers": answers, "descriptor_context": descriptors})
        if after < current:
            report["steps"].append({"strategy": name, "saved_tokens": current - after})
            current = after
        if current <= budget:
            break
    report.update(tokens_after=current, applied=bool(report["steps"]), over_budget=current > budget)
    return answers, descriptors, report
