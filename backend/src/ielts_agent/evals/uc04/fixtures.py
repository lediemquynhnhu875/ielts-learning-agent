"""Synthetic contract fixture, not an IELTS language-quality benchmark.

Gold answers are snapshotted from the authored fixture before candidate corruption.
They do not represent reasoning by a real independent model.
The repeated neutral filler deliberately tests word-count contracts only.
"""

from copy import deepcopy


FACTS = [
    "The reserve opens every Monday for local visitors.",
    "The main entrance faces the river.",
    "Volunteers wear red badges during their shift.",
    "The visitor centre closes at six in the evening.",
    "Visitors travel around the reserve by bicycle.",
    "Workers collect rubbish in blue bags.",
    "The reserve offers workshops about local wildlife.",
    "The workshop takes place in the library.",
    "Every visitor receives clean water at the entrance.",
    "Children must stay with an adult throughout their visit.",
]

# (kind, prompt, options, answer, evidence-index); None means NOT GIVEN.
ITEMS = [
    ("true_false_not_given", "The reserve opens on Monday.", {}, "TRUE", 0),
    ("multiple_choice", "What does the main entrance face?", {"A":"The river", "B":"The forest", "C":"The station"}, "A", 1),
    ("sentence_completion", "Volunteers wear ____. Write NO MORE THAN TWO WORDS.", {}, "red badges", 2),
    ("true_false_not_given", "The visitor centre closes at nine in the evening.", {}, "FALSE", 3),
    ("multiple_choice", "How do visitors travel around the reserve?", {"A":"By bicycle", "B":"By train", "C":"By car"}, "A", 4),
    ("sentence_completion", "Workers collect rubbish in ____. Write NO MORE THAN TWO WORDS.", {}, "blue bags", 5),
    ("true_false_not_given", "The reserve receives more visitors than every other reserve.", {}, "NOT GIVEN", None),
    ("multiple_choice", "Where is the workshop held?", {"A":"The library", "B":"The stadium", "C":"The hospital"}, "A", 7),
    ("sentence_completion", "Visitors receive ____. Write NO MORE THAN TWO WORDS.", {}, "clean water", 8),
    ("true_false_not_given", "Children must stay with an adult.", {}, "TRUE", 9),
]


def fixture(skill: str, *, one_word: bool = False, count: int = 10) -> tuple[dict, dict]:
    text = " ".join(FACTS)
    # Non-factual filler contains none of the question answers or comparisons.
    filler = "This educational example describes routine activities and encourages careful observation of the surrounding environment."
    target = 650 if skill == "reading" else 500
    while len(text.split()) < target:
        text += " " + filler
    questions, gold = [], []
    for offset in range(count):
        index = offset + 1
        kind, prompt, options, answer, evidence_index = ITEMS[offset % len(ITEMS)]
        if kind == "sentence_completion" and one_word:
            prompt = prompt.replace("____", answer.split()[0] + " ____")
            answer = answer.split()[-1]
            prompt = prompt.replace("TWO WORDS", "ONE WORD")
        evidence = FACTS[evidence_index] if evidence_index is not None else None
        reason = "The quoted sentence establishes this answer." if evidence else "No comparison with other reserves is stated."
        questions.append({
            "id":f"q{index}", "kind":kind, "prompt":prompt, "options":deepcopy(options),
            "answer":answer, "word_limit":(1 if one_word else 2) if kind == "sentence_completion" else None,
            "paragraph_id":None, "evidence_span":evidence, "explanation":"Generator explanation; must be replaced by independent evidence.",
        })
        gold.append({"id":f"q{index}", "answer":answer, "evidence_span":evidence, "reason":reason})
    return {"title":"A synthetic reserve visit", "text":text, "questions":questions}, {"answers":gold}
