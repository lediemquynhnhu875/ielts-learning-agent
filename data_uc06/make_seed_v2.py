#!/usr/bin/env python3
"""Seed UC-05 (Study Planner) + UC-06 (SRS) - người học GIẢ LẬP, tái lập được (random seed cố định).

Chạy:   python make_seed_v2.py [--learners N] [--out DIR] [--schema PATH] [--with-plans]
                               [--uc05-models PATH] [--uc06-models PATH]
Sinh:   csv/<bảng>.csv (cột + thứ tự cột = app/db/schema.sql), import.sql, seed.json, expected.json,
        csv/deleted_memory_key.csv (KHÔNG import), uc06_answer_grading.csv, human_eval/*.csv
Nạp:    cd <thư mục chứa csv/>  &&  psql -d "$env:DATABASE_URL" -f import.sql
Cuối script chạy validator (khoá ngoại, CHECK, SM-2, edge case...). Fail -> exit code 1.
Mọi 'ground truth' trong expected.json do CODE tính, không có nhãn nào do LLM gán.
"""
import argparse, csv, hashlib, importlib.util, json, math, pathlib, random, re, sys
from datetime import date, datetime, timedelta, timezone

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = pathlib.Path(__file__).resolve().parent
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--learners", type=int, default=30, help="số người học (>= 25; 25 người đầu là case cố định)")
ap.add_argument("--out", default=str(HERE), help="thư mục xuất (mặc định: cạnh script)")
ap.add_argument("--schema", default=None, help="đường dẫn app/db/schema.sql để đối chiếu cột (mặc định: tự tìm)")
ap.add_argument("--today", type=date.fromisoformat, default=date(2026, 10, 24),
                help="ngày mốc sinh seed theo ISO YYYY-MM-DD (mặc định giữ ngày seed v3)")
ap.add_argument("--with-plans", action="store_true", help="sinh thêm study_plan/plan_item/plan_item_target cho 4 learner (test replan)")
ap.add_argument("--uc05-models", default=None)
ap.add_argument("--uc06-models", default=None)
A = ap.parse_args()
if A.learners < 25:
    ap.error("--learners phải >= 25 (25 learner đầu là các case cố định)")
N = A.learners
OUT = pathlib.Path(A.out).resolve()
CSV = OUT / "csv"
HE = OUT / "human_eval"
for p in (OUT, CSV, HE):
    p.mkdir(parents=True, exist_ok=True)

TODAY = A.today
PLAN_START = TODAY + timedelta(days=(7 - TODAY.weekday()) % 7 or 7)  # next Monday = week 1, day 1
UTC = timezone.utc
rng = random.Random(int(TODAY.strftime("%Y%m%d")))

SKILLS = ["Writing", "Speaking", "Reading", "Listening"]
PFX = {"WRT": "Writing", "SPK": "Speaking", "RDG": "Reading", "LST": "Listening"}
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
KEY_RE = re.compile(r"^[A-Z]{3}\.[A-Z_]+\.[A-Z_]+$")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def uid(kind, n): return f"{kind:08x}-0000-0000-0000-{n:012d}"
def ts(d, h=9, m=0): return datetime(d.year, d.month, d.day, h, m, tzinfo=UTC).isoformat().replace("+00:00", "Z")
def iso(dt): return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")
def ago(n): return TODAY - timedelta(days=n)
def ielts_round(x): return math.floor(x * 2 + 0.5) / 2
def r5(x): return round(x * 2) / 2
def clamp(x, lo, hi): return max(lo, min(hi, x))


# ------------------------------------------------------------------ taxonomy
# code, skill, category, mô tả điểm yếu (tiếng Anh, dùng cho memory_entry.weakness - giữ như seed cũ)
TAX = [
 ("WRT.GRA.TENSE", "Writing", "Grammar", "Inconsistent verb tense usage"),
 ("WRT.GRA.ARTICLE", "Writing", "Grammar", "Missing article before singular countable noun"),
 ("WRT.GRA.PLURAL", "Writing", "Grammar", "Drops plural -s on countable nouns"),
 ("WRT.GRA.SUBJ_VERB", "Writing", "Grammar", "Subject-verb agreement errors"),
 ("WRT.GRA.PREPOSITION", "Writing", "Grammar", "Wrong preposition after verb/adjective"),
 ("WRT.GRA.RUN_ON", "Writing", "Grammar", "Run-on sentences and comma splices"),
 ("WRT.LEX.COLLOCATION", "Writing", "Lexis", "Wrong collocations (make/do, heavy/strong)"),
 ("WRT.LEX.REPETITION", "Writing", "Lexis", "Repeats the same words instead of paraphrasing"),
 ("WRT.LEX.WORD_FORM", "Writing", "Lexis", "Wrong word form (noun/verb/adjective)"),
 ("WRT.LEX.INFORMAL", "Writing", "Lexis", "Informal register in academic writing"),
 ("WRT.COH.LINKERS", "Writing", "Cohesion", "Mechanical overuse of Firstly/Secondly linkers"),
 ("WRT.COH.PARAGRAPHING", "Writing", "Cohesion", "Weak paragraphing, no clear topic sentences"),
 ("WRT.TSK.OFF_TOPIC", "Writing", "Task", "Does not address all parts of the question"),
 ("WRT.TSK.NO_OVERVIEW", "Writing", "Task", "Task 1 lacks an overview paragraph"),
 ("WRT.TSK.UNDER_LENGTH", "Writing", "Task", "Essay under the minimum word count"),
 ("WRT.TSK.NO_POSITION", "Writing", "Task", "Position not clear throughout the essay"),
 ("SPK.FLU.SHORT_ANSWERS", "Speaking", "Fluency", "Part 1 answers too short"),
 ("SPK.FLU.HESITATION", "Speaking", "Fluency", "Frequent long pauses and fillers"),
 ("SPK.LEX.LIMITED_RANGE", "Speaking", "Lexis", "Limited vocabulary range, repeated basic words"),
 ("SPK.GRA.SIMPLE_ONLY", "Speaking", "Grammar", "Uses only simple sentence structures"),
 ("SPK.COH.NO_EXAMPLES", "Speaking", "Coherence", "Part 3 answers lack reasons or examples"),
 ("RDG.TFNG.NG_FALSE", "Reading", "Strategy", "Confuses Not Given with False"),
 ("RDG.MH.PARAGRAPH_MATCH", "Reading", "Strategy", "Matching headings: picks by keyword not main idea"),
 ("RDG.SPL.WORD_LIMIT", "Reading", "Accuracy", "Exceeds word limit in completion answers"),
 ("RDG.SPL.SPELLING", "Reading", "Accuracy", "Misspells answers in completion tasks"),
 ("RDG.TIM.SLOW", "Reading", "Strategy", "Runs out of time on passage 3"),
 ("RDG.SCAN.KEYWORD", "Reading", "Strategy", "Weak scanning for keywords and synonyms"),
 ("LST.SPL.PLURAL", "Listening", "Spelling", "Drops plural -s in completion answers"),
 ("LST.NUM.NUMBERS", "Listening", "Accuracy", "Mishears numbers and dates"),
 ("LST.SPL.SPELLING", "Listening", "Spelling", "Spelling errors in names and places"),
 ("LST.MCQ.DISTRACTOR", "Listening", "Strategy", "Falls for distractors in multiple choice"),
 ("LST.MAP.DIRECTION", "Listening", "Strategy", "Loses track of directions in map tasks"),
]
DEPRECATED = [("WRT.LEX.COLLOC_OLD", "WRT.LEX.COLLOCATION"), ("WRT.GRA.ARTICLES_OLD", "WRT.GRA.ARTICLE")]
TAXD = {t[0]: t for t in TAX}
assert all(KEY_RE.match(t[0]) for t in TAX) and all(KEY_RE.match(c) for c, _ in DEPRECATED)
assert all(PFX[t[0][:3]] == t[1] for t in TAX), "tiền tố mã không khớp skill"
VI = {  # label, description (tiếng Việt) - bắt buộc NOT NULL trong schema
 "WRT.GRA.TENSE": ("Sai thì của động từ", "Dùng thì động từ không nhất quán trong cùng một đoạn văn."),
 "WRT.GRA.ARTICLE": ("Thiếu mạo từ", "Bỏ quên a/an/the trước danh từ đếm được số ít."),
 "WRT.GRA.PLURAL": ("Thiếu -s số nhiều", "Quên thêm -s/-es cho danh từ đếm được số nhiều."),
 "WRT.GRA.SUBJ_VERB": ("Lỗi hòa hợp chủ vị", "Động từ không hòa hợp với chủ ngữ số ít hoặc số nhiều."),
 "WRT.GRA.PREPOSITION": ("Sai giới từ", "Dùng sai giới từ sau động từ hoặc tính từ."),
 "WRT.GRA.RUN_ON": ("Câu dính liền", "Nối nhiều mệnh đề bằng dấu phẩy mà thiếu liên từ."),
 "WRT.LEX.COLLOCATION": ("Sai kết hợp từ", "Dùng sai collocation, ví dụ make/do hoặc heavy/strong."),
 "WRT.LEX.REPETITION": ("Lặp từ", "Lặp lại cùng một từ thay vì diễn đạt lại (paraphrase)."),
 "WRT.LEX.WORD_FORM": ("Sai dạng từ", "Nhầm dạng danh từ, động từ, tính từ của cùng một từ gốc."),
 "WRT.LEX.INFORMAL": ("Văn phong thân mật", "Dùng từ ngữ thân mật trong bài viết học thuật."),
 "WRT.COH.LINKERS": ("Lạm dụng từ nối", "Dùng máy móc Firstly/Secondly khiến bài thiếu tự nhiên."),
 "WRT.COH.PARAGRAPHING": ("Chia đoạn yếu", "Đoạn văn thiếu câu chủ đề rõ ràng."),
 "WRT.TSK.OFF_TOPIC": ("Lạc đề", "Không trả lời đủ các phần của đề bài."),
 "WRT.TSK.NO_OVERVIEW": ("Thiếu overview Task 1", "Bài Task 1 không có đoạn tổng quan."),
 "WRT.TSK.UNDER_LENGTH": ("Thiếu số từ", "Bài viết ngắn hơn số từ tối thiểu."),
 "WRT.TSK.NO_POSITION": ("Quan điểm không rõ", "Quan điểm không nhất quán xuyên suốt bài luận."),
 "SPK.FLU.SHORT_ANSWERS": ("Trả lời quá ngắn", "Câu trả lời Part 1 chỉ có một vế, thiếu mở rộng."),
 "SPK.FLU.HESITATION": ("Ngập ngừng nhiều", "Dừng lâu và dùng nhiều từ đệm khi nói."),
 "SPK.LEX.LIMITED_RANGE": ("Vốn từ hạn chế", "Lặp lại các từ cơ bản, thiếu đa dạng từ vựng."),
 "SPK.GRA.SIMPLE_ONLY": ("Chỉ dùng câu đơn", "Hầu như không dùng câu phức khi nói."),
 "SPK.COH.NO_EXAMPLES": ("Thiếu lý do, ví dụ", "Câu trả lời Part 3 không có lý do hay ví dụ minh họa."),
 "RDG.TFNG.NG_FALSE": ("Nhầm Not Given với False", "Chọn False khi thông tin thực chất không được đề cập."),
 "RDG.MH.PARAGRAPH_MATCH": ("Chọn heading theo từ khóa", "Nối heading theo từ khóa thay vì ý chính của đoạn."),
 "RDG.SPL.WORD_LIMIT": ("Vượt giới hạn từ", "Điền quá số từ cho phép ở dạng bài điền từ."),
 "RDG.SPL.SPELLING": ("Sai chính tả khi điền", "Viết sai chính tả đáp án ở dạng bài điền từ."),
 "RDG.TIM.SLOW": ("Hết giờ ở passage 3", "Không đủ thời gian hoàn thành passage cuối."),
 "RDG.SCAN.KEYWORD": ("Scan từ khóa yếu", "Khó nhận ra từ khóa và từ đồng nghĩa trong bài đọc."),
 "LST.SPL.PLURAL": ("Thiếu -s khi điền", "Bỏ -s số nhiều khi điền đáp án bài nghe."),
 "LST.NUM.NUMBERS": ("Nghe sai số", "Nghe nhầm số và ngày tháng."),
 "LST.SPL.SPELLING": ("Sai chính tả tên riêng", "Viết sai chính tả tên người và địa danh."),
 "LST.MCQ.DISTRACTOR": ("Sập bẫy đáp án nhiễu", "Chọn nhầm đáp án gây nhiễu ở dạng trắc nghiệm."),
 "LST.MAP.DIRECTION": ("Lạc hướng ở bài map", "Mất dấu chỉ dẫn phương hướng ở dạng bài bản đồ."),
 "WRT.LEX.COLLOC_OLD": ("Sai kết hợp từ (mã cũ)", "Mã cũ, đã thay bằng WRT.LEX.COLLOCATION."),
 "WRT.GRA.ARTICLES_OLD": ("Thiếu mạo từ (mã cũ)", "Mã cũ, đã thay bằng WRT.GRA.ARTICLE."),
}
QUOTES = {  # câu ngắn TỰ VIẾT, cố ý chứa đúng lỗi của weakness_key
 "WRT.GRA.TENSE": ["Last year I go to Da Nang and see the beach.", "Yesterday the government announces a new rule."],
 "WRT.GRA.ARTICLE": ["She bought new laptop for her study.", "Government should build bridge in rural areas."],
 "WRT.GRA.PLURAL": ["There are many problem in big city.", "Each student have different learning style."],
 "WRT.GRA.SUBJ_VERB": ["The number of students have increased.", "Traffic jams is a serious issue."],
 "WRT.GRA.PREPOSITION": ["She is good in math but afraid from exams.", "People depend of technology too much."],
 "WRT.GRA.RUN_ON": ["Traffic is bad, it causes pollution, people get sick."],
 "WRT.LEX.COLLOCATION": ["Many people do a mistake when choosing majors.", "The city has strong traffic in the morning."],
 "WRT.LEX.REPETITION": ["Pollution is bad. Pollution makes bad health and bad life."],
 "WRT.LEX.WORD_FORM": ["The economic of Vietnam is grow fast.", "Education is very importance for children."],
 "WRT.LEX.INFORMAL": ["Kids nowadays are totally addicted to their phones, so lame."],
 "WRT.COH.LINKERS": ["Firstly, ... Secondly, ... Thirdly, ... Lastly, ..."],
 "WRT.COH.PARAGRAPHING": ["[one 280-word block with no topic sentences]"],
 "WRT.TSK.OFF_TOPIC": ["Technology is very popular nowadays and many people like it."],
 "WRT.TSK.NO_OVERVIEW": ["[Task 1: goes straight to figures, no overview paragraph]"],
 "WRT.TSK.UNDER_LENGTH": ["[Task 2 essay: 187 words, minimum is 250]"],
 "WRT.TSK.NO_POSITION": ["In my opinion both sides are good, I do not know which is better."],
 "SPK.FLU.SHORT_ANSWERS": ["Examiner: Do you work? Learner: Yes."],
 "SPK.FLU.HESITATION": ["Um... well... I think... um... maybe... the, the city is... um... big."],
 "SPK.LEX.LIMITED_RANGE": ["It is very good. The food is very good and the people are very good."],
 "SPK.GRA.SIMPLE_ONLY": ["I like music. I listen every day. It is fun."],
 "SPK.COH.NO_EXAMPLES": ["Examiner: Why do people travel? Learner: Because they like it."],
 "RDG.TFNG.NG_FALSE": ["Q27: answered FALSE, but the passage does not mention it (NOT GIVEN)."],
 "RDG.MH.PARAGRAPH_MATCH": ["Q14: picked heading iv because the word 'water' appears in paragraph C."],
 "RDG.SPL.WORD_LIMIT": ["Q31: wrote 'the rapid growth of urban population', limit is TWO WORDS."],
 "RDG.SPL.SPELLING": ["Q36: wrote 'enviroment', correct spelling is 'environment'."],
 "RDG.TIM.SLOW": ["Passage 3: only 6 of 13 questions answered when time ran out."],
 "RDG.SCAN.KEYWORD": ["Q9: searched for 'cheap' but the text says 'inexpensive'."],
 "LST.SPL.PLURAL": ["Q5: wrote 'brochure', the audio says 'brochures'."],
 "LST.NUM.NUMBERS": ["Q8: wrote 15th, the speaker said 50th."],
 "LST.SPL.SPELLING": ["Q3: wrote 'Cambrige Street', correct is 'Cambridge Street'."],
 "LST.MCQ.DISTRACTOR": ["Q22: chose B after the speaker corrected themselves to C."],
 "LST.MAP.DIRECTION": ["Q17: placed the library left of the park, the speaker said right."],
}
assert set(QUOTES) == set(TAXD), set(TAXD) ^ set(QUOTES)
assert set(VI) == set(TAXD) | {c for c, _ in DEPRECATED}

# ------------------------------------------------------------------ ngân hàng từ vựng (tự viết, ví dụ CHỨA từ đích)
V = """maintain|duy trì|maintain a balance|Students should maintain a balance between study and rest.
mitigate|giảm nhẹ|mitigate the impact|Better planning can mitigate the impact of flooding.
sustainable|bền vững|sustainable development|Sustainable development needs long-term planning.
tackle|giải quyết|tackle a problem|Governments must tackle unemployment among graduates.
consume|tiêu thụ|consume energy|Factories consume large amounts of energy.
implement|thực thi|implement a policy|The city plans to implement a new parking policy.
enhance|nâng cao|enhance productivity|Online tools can enhance productivity in the workplace.
contribute|đóng góp|contribute to growth|Tourism can contribute to economic growth in many provinces.
impact|tác động|have a negative impact|Heavy traffic has a negative impact on air quality.
shortage|sự thiếu hụt|a severe shortage|There is a severe shortage of skilled nurses.
reduce|giảm|reduce pollution|Metro lines reduce pollution in crowded cities.
promote|thúc đẩy|promote healthy lifestyles|Schools should promote healthy lifestyles.
encourage|khuyến khích|encourage students to|Teachers encourage students to ask questions.
afford|đủ khả năng chi trả|afford a home|Many young people cannot afford a home in the city.
attitude|thái độ|a positive attitude|A positive attitude helps learners stay motivated.
benefit|lợi ích|benefit from|Children benefit from learning a second language early.
consequence|hậu quả|face the consequences|Drivers who speed must face the consequence of their actions.
disadvantage|bất lợi|a major disadvantage|A major disadvantage of remote work is isolation.
distract|làm xao nhãng|distract from study|Phones often distract students from study.
emphasis|sự nhấn mạnh|place emphasis on|Universities place emphasis on research skills.
establish|thành lập|establish a company|She wants to establish a company after graduation.
expand|mở rộng|expand rapidly|Online shopping has expanded rapidly in Vietnam.
factor|yếu tố|a key factor|Cost is a key factor when choosing a university.
generate|tạo ra|generate income|Street food markets generate income for many families.
regulate|điều tiết|regulate prices|Authorities should regulate prices during shortages.
inevitable|không thể tránh khỏi|an inevitable result|Change is an inevitable result of urban growth.
integrate|hòa nhập|integrate into society|Migrants need support to integrate into society.
invest|đầu tư|invest in education|Governments should invest in education.
obstacle|trở ngại|overcome an obstacle|Language is a common obstacle for new students.
priority|ưu tiên|give priority to|Cities should give priority to public transport.
reliable|đáng tin cậy|a reliable source|News from a reliable source is easier to trust.
resource|nguồn lực|limited resources|Rural schools often have limited resources.
stress|căng thẳng|under stress|Many students feel under stress before exams.
urban|thuộc đô thị|urban areas|Urban areas face serious housing problems.
vital|thiết yếu|play a vital role|Teachers play a vital role in society.
widespread|phổ biến rộng rãi|widespread use|The widespread use of motorbikes causes congestion.
access|tiếp cận|have access to|Rural pupils should have access to the internet.
adopt|áp dụng|adopt a strategy|Companies adopt a flexible strategy to stay competitive.
aspect|khía cạnh|an important aspect|Time management is an important aspect of exam success.
trend|xu hướng|a growing trend|Remote study is a growing trend among adults.
commute|đi lại hằng ngày|daily commute|Her daily commute takes about an hour.
diverse|đa dạng|a diverse range|The university offers a diverse range of courses.
deteriorate|xấu đi|deteriorate rapidly|Air quality can deteriorate rapidly in winter.
fluctuate|dao động|fluctuate widely|Prices fluctuate widely during the holiday season.
allocate|phân bổ|allocate funds|The council will allocate funds to new parks.
curb|hạn chế|curb emissions|New rules aim to curb emissions from factories.
incentive|động lực khuyến khích|offer incentives|Companies offer incentives to attract skilled workers.
outweigh|vượt trội hơn|outweigh the drawbacks|The benefits of cycling outweigh the drawbacks."""
VOCAB = [tuple(l.split("|")) for l in V.splitlines()]
assert len(VOCAB) == 48 and all(len(v) == 4 for v in VOCAB)


def stem_in(word, text):
    w = word.lower()
    return w[:max(4, len(w) - 2)] in text.lower()


assert all(stem_in(w, ex) for w, _, _, ex in VOCAB), [w for w, _, _, ex in VOCAB if not stem_in(w, ex)]

# ------------------------------------------------------------------ content_item (tự bịa, không phải đề thật)
TOPICS = ["Urban Gardens", "Remote Working", "Coastal Erosion", "Language Learning", "Public Transport",
          "Renewable Energy", "Sleep and Memory", "Tourism Impact", "Online Education", "Food Waste"]
TITLE = {"Reading": "Reading Passage", "Writing": "Writing Task 2", "Listening": "Listening Section 3", "Speaking": "Speaking Part 3"}
ITEMS, ITEMS_BY_SKILL = [], {s: [] for s in SKILLS}
for s in SKILLS:
    for i, tp in enumerate(TOPICS, 1):
        it = dict(id=uid(10, len(ITEMS) + 1), skill=s, title=f"{TITLE[s]} - {tp}", source_ref=f"SEED-{s[:3].upper()}-{i:03d}")
        ITEMS.append(it); ITEMS_BY_SKILL[s].append(it)


# ------------------------------------------------------------------ SM-2 (khớp app/agents/uc06_srs/sm2.py và test của app)
def sm2(ease, reps, itv, q):
    if q < 3:                         # trượt: reset repetitions/interval, KHÔNG đổi ease
        return ease, 0, 1
    reps += 1
    itv = 1 if reps == 1 else 6 if reps == 2 else round(itv * ease)   # dùng ease TRƯỚC khi cập nhật
    ease = max(1.3, ease + 0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    return round(ease, 3), reps, itv  # schema: NUMERIC(5,3)


def draw_q(): return rng.choices([0, 1, 2, 3, 4, 5], [5, 7, 10, 20, 30, 28])[0]


REV, CARDS, OLD = [], [], {}          # OLD[learner] = số ngày xa nhất có hoạt động (để suy ra created_at)


def classify(due, hist):
    if not hist: return "new"
    if due < TODAY: return "overdue"
    if due == TODAY: return "due_today"
    return "soon" if (due - TODAY).days <= 3 else "later"


def sim_card(lid, entry_id, word_t, target, start_rng=(5, 90), cap=None):
    w, mn, col, ex = word_t
    for _ in range(1500):
        d0 = ago(rng.randint(0, 3)) if target == "new" else ago(rng.randint(*start_rng))
        ease, reps, itv, due, d, hist = 2.5, 0, 1, d0, d0, []
        if target != "new":
            while not (d > TODAY or (cap and d > cap)):
                q = draw_q(); eb, rb, ib, db = ease, reps, itv, due
                ease, reps, itv = sm2(ease, reps, itv, q); due = d + timedelta(days=itv)
                hist.append((d, q, eb, ease, rb, reps, ib, itv, db, due))
                d = due + timedelta(days=rng.choice([0, 0, 0, 1, 2]))
            if not hist: continue
        cls = classify(due, hist)
        if cls != target: continue
        cid = uid(2, len(CARDS) + 1)
        for (dd, q, eb, ea, rb, ra, ib, ia, db, da) in hist:
            REV.append(dict(id=uid(3, len(REV) + 1), card_id=cid, learner_id=lid, quality=q,
                            reviewed_at=ts(dd, rng.randint(18, 21), rng.randint(0, 59)),
                            ease_before=eb, ease_after=ea, repetitions_before=rb, repetitions_after=ra,
                            interval_before=ib, interval_after=ia, due_date_before=db.isoformat(), due_date_after=da.isoformat()))
        created = ts(d0, 9)
        CARDS.append(dict(id=cid, learner_id=lid, entry_id=entry_id, word=w, meaning=mn, collocation=col, example=ex,
                          ease=ease, repetitions=reps, interval_days=itv, due_date=due.isoformat(),
                          created_at=created, updated_at=REV[-1]["reviewed_at"] if hist else created, _cls=cls))
        OLD[lid] = max(OLD.get(lid, 0), (TODAY - d0).days)
        return
    raise RuntimeError(f"không mô phỏng được thẻ loại {target} (start={start_rng}, cap={cap})")


# ------------------------------------------------------------------ định nghĩa người học
DEF_MIX = dict(new=.30, overdue=.20, due_today=.15, soon=.25, later=.10)   # 30% mới / 40% đang học / 20% quá hạn / 10% chưa đến hạn
E = lambda k, c, s, f, l, m=None: (k, c, s, f, l, m)
SPECS = {
 1: dict(tag="main_full_history", skills=dict(Writing=5.0, Speaking=5.5, Reading=6.5, Listening=6.0), target=7.0, exam=date(2026, 12, 20), hours=10, rest=["Sunday"],
         entries=[E("WRT.GRA.TENSE", 8, "active", 85, 4, .30), E("WRT.GRA.ARTICLE", 6, "active", 80, 6, .35), E("WRT.LEX.COLLOCATION", 5, "active", 70, 9, .40),
                  E("SPK.FLU.SHORT_ANSWERS", 4, "active", 40, 12, .45), E("RDG.TFNG.NG_FALSE", 3, "improving", 50, 15, .55), E("WRT.COH.LINKERS", 2, "resolved", 75, 30, .90)],
         n_cards=12, mix=dict(new=.2, overdue=.3, due_today=.2, soon=.15, later=.15)),
 2: dict(tag="eval1_new_learner_no_memory", skills=dict(Writing=5.0, Speaking=5.0, Reading=5.5, Listening=5.0), target=6.5, exam=TODAY + timedelta(days=112), hours=8, rest=["Sunday"], entries=[], n_cards=0),
 3: dict(tag="eval2_repeat_same_error_merge", skills=dict(Writing=5.0, Speaking=5.5, Reading=6.0, Listening=5.5), target=6.5, exam=TODAY + timedelta(days=78), hours=8, rest=["Saturday"],
         entries=[E("WRT.GRA.TENSE", 3, "active", 21, 7, .35)], n_cards=3),
 4: dict(tag="eval3_improving_to_resolved", skills=dict(Writing=6.0, Speaking=5.5, Reading=6.0, Listening=6.0), target=7.0, exam=TODAY + timedelta(days=98), hours=10, rest=["Sunday"],
         entries=[E("SPK.FLU.SHORT_ANSWERS", 5, "improving", 60, 14, .80), E("WRT.GRA.ARTICLE", 4, "improving", 60, 14, .78)], n_cards=6),
 5: dict(tag="eval4_deleted_memory", skills=dict(Writing=5.0, Speaking=5.5, Reading=6.0, Listening=5.5), target=6.5, exam=TODAY + timedelta(days=73), hours=8, rest=["Sunday"],
         entries=[E("WRT.GRA.TENSE", 4, "active", 40, 5, .40)], deleted=["WRT.TSK.OFF_TOPIC"], n_cards=5),
 6: dict(tag="eval5_exam_in_14_days_3h", skills=dict(Writing=5.0, Speaking=5.5, Reading=5.5, Listening=6.0), target=6.5, exam=TODAY + timedelta(days=14), hours=3, rest=["Sunday"],
         entries=[E("WRT.GRA.TENSE", 5, "active", 30, 3, .30), E("RDG.TFNG.NG_FALSE", 4, "active", 30, 5, .35), E("WRT.LEX.COLLOCATION", 3, "active", 25, 8, .40)], n_cards=6),
 7: dict(tag="inactive_12_months", inactive=True, skills=dict(Writing=5.5, Speaking=5.5, Reading=6.0, Listening=6.0), target=6.5, exam=TODAY + timedelta(days=120), hours=6, rest=[],
         entries=[E("WRT.GRA.PLURAL", 6, "active", 520, 410, .30), E("WRT.LEX.REPETITION", 3, "active", 500, 415, .40), E("LST.NUM.NUMBERS", 2, "improving", 480, 420, .60)],
         n_cards=5, mix=dict(overdue=1.0), start=(420, 520), cap=ago(400)),
 8: dict(tag="zero_cards_due", skills=dict(Writing=5.5, Speaking=6.0, Reading=6.5, Listening=6.0), target=7.0, exam=TODAY + timedelta(days=90), hours=10, rest=["Sunday"], n_cards=8, mix=dict(soon=.5, later=.5)),
 9: dict(tag="many_cards_due_20plus", skills=dict(Writing=5.0, Speaking=5.0, Reading=5.5, Listening=5.5), target=6.5, exam=TODAY + timedelta(days=100), hours=12, rest=[], n_cards=24, mix=dict(overdue=.6, due_today=.4)),
 10: dict(tag="no_placement", skills=None, target=6.5, exam=TODAY + timedelta(days=60), hours=8, rest=["Sunday"],
          entries=[E("WRT.GRA.SUBJ_VERB", 4, "active", 30, 6, .35), E("WRT.TSK.NO_OVERVIEW", 2, "active", 20, 6, .40)], n_cards=4),
 11: dict(tag="skipped_speaking_low_confidence", skills=dict(Writing=5.5, Speaking=None, Reading=6.0, Listening=6.0), target=6.5, exam=TODAY + timedelta(days=85), hours=8, rest=["Sunday"],
          entries=[E("WRT.COH.PARAGRAPHING", 3, "active", 35, 8, .40)], n_cards=4),
 12: dict(tag="target_equals_current_maintenance", skills=dict(Writing=6.0, Speaking=6.0, Reading=6.0, Listening=6.0), target=6.0, exam=TODAY + timedelta(days=170), hours=5, rest=[],
          entries=[E("WRT.LEX.INFORMAL", 3, "resolved", 90, 40, .92)], n_cards=3),
}
FORCED = {13: "expired_goal", 14: "skipped_speaking_low_confidence", 15: "skipped_speaking_low_confidence",
          16: "zero_memory_entries", 17: "zero_memory_entries", 18: "new_user_few_entries", 19: "new_user_few_entries",
          20: "new_user_few_entries", 21: "deleted_memory", 22: "deleted_memory", 23: "deleted_memory",
          24: "two_goals_latest_wins", 25: "two_goals_latest_wins"}
for n in range(13, N + 1):  # ngẫu nhiên có phân tầng + phủ quota edge case
    tag = FORCED.get(n, "random")
    cur = rng.choice([4.0, 4.5, 5.0, 5.0, 5.5, 5.5, 6.0, 6.0, 6.5, 7.0, 7.5])
    sk = {s: clamp(r5(cur + rng.choice([-1, -.5, 0, 0, .5, 1])), 4.0, 7.5) for s in SKILLS}
    if rng.random() < .25:                       # người học lệch kỹ năng
        sk["Reading"], sk["Writing"] = clamp(r5(cur + 1.5), 4.0, 7.5), clamp(r5(cur - 1.0), 4.0, 7.5)
    if tag == "skipped_speaking_low_confidence": sk["Speaking"] = None
    known = [b for b in sk.values() if b is not None]
    mean = sum(known) / len(known)
    target = clamp(ielts_round(mean) + rng.choice([.5, 1.0, 1.0, 1.5]), 6.0, 8.0)
    if target <= mean: target = 8.0
    sp = dict(tag=tag, skills=sk, target=target, exam=TODAY + timedelta(days=rng.randint(14, 183)),
              hours=rng.choice([3, 5, 6, 8, 10, 12, 15, 20]),
              rest=rng.choice([[], ["Sunday"], ["Sunday"], ["Saturday", "Sunday"], ["Wednesday"]]),
              entries=None, n_cards=rng.choice([0, 3, 5, 8, 12, 16, 20, 25]), place_k=rng.choice([2, 3, 4, 4, 4]))
    if tag == "expired_goal": sp["exam"] = TODAY - timedelta(days=rng.randint(5, 40)); sp["expired"] = True
    if tag == "zero_memory_entries": sp["entries"] = []
    if tag == "new_user_few_entries": sp.update(new_user=True, n_cards=3, start=(1, 12), mix=dict(new=.6, overdue=.4))
    if tag == "deleted_memory": sp["deleted_random"] = rng.choice([1, 2])
    if tag == "two_goals_latest_wins": sp["two_goals"] = True
    SPECS[n] = sp

# ------------------------------------------------------------------ dựng dữ liệu
tombs, EVID, ENTRIES, ATT, SESS = [], [], [], [], []
GOALS, PLACE_RES, PLACE_SK, PLACE = [], [], [], {}
learners = []


def make_attempt(lid, skill, day, text):
    sid, aid = uid(9, len(SESS) + 1), uid(8, len(ATT) + 1)
    start = datetime(day.year, day.month, day.day, 8, 30, tzinfo=UTC)
    voice = skill == "Speaking"
    SESS.append(dict(id=sid, learner_id=lid, started_at=iso(start), ended_at=iso(start + timedelta(minutes=35))))
    ATT.append(dict(id=aid, learner_id=lid, session_id=sid, item_id=rng.choice(ITEMS_BY_SKILL[skill])["id"], skill=skill,
                    mode="voice" if voice else "text", text_or_transcript=text, audio_uri=f"seed://audio/{aid}.wav" if voice else None,
                    submitted_at=iso(start + timedelta(minutes=30)), raw_score=round(rng.uniform(3.5, 8.0), 2)))
    return aid


def make_entries(lid, sp):
    skills = sp.get("skills") or {}
    if sp.get("entries") is not None:
        ents = sp["entries"]
    elif sp.get("new_user"):
        ents = []
        for k in rng.sample([t[0] for t in TAX], rng.choice([1, 2])):
            f = rng.randint(3, 14); ents.append((k, rng.randint(1, 3), "active", f, rng.randint(0, f - 2), None))
    else:
        weights = {t[0]: (9 - (skills.get(t[1]) if skills.get(t[1]) is not None else 5.5)) ** 2 for t in TAX}
        pool, picks = list(weights), []
        for _ in range(rng.choice([1, 2, 3, 3, 4, 5, 6, 7, 8])):
            k = rng.choices(pool, [weights[p] for p in pool])[0]; pool.remove(k); picks.append(k)
        ents = []
        for k in picks:
            st = rng.choices(["active", "improving", "resolved"], [60, 25, 15])[0]
            c = {"active": rng.randint(3, 15), "improving": rng.randint(3, 12), "resolved": rng.randint(2, 8)}[st]
            f = rng.randint(30, 220); l = {"active": rng.randint(1, 14), "improving": rng.randint(5, 25), "resolved": rng.randint(20, 60)}[st]
            ents.append((k, c, st, f, min(l, f - 1), None))
    out = []
    for k, c, st, f, l, m in ents:
        m = m if m is not None else {"active": round(rng.uniform(.05, .45), 2), "improving": round(rng.uniform(.5, .8), 2), "resolved": round(rng.uniform(.85, .98), 2)}[st]
        t = TAXD[k]
        out.append(dict(id=uid(1, len(ENTRIES) + len(out) + 1), learner_id=lid, weakness_key=k, skill=t[1], category=t[2], weakness=t[3],
                        count=c, mastery=m, status=st, first_seen=ts(ago(f)), last_seen=ts(ago(l), 10), _f=f, _l=l))
        OLD[lid] = max(OLD.get(lid, 0), f)
    return out


def add_evidence(e):
    n_ev, f, l = min(e["count"], 3), e["_f"], e["_l"]
    days = [l] + ([f] if n_ev >= 2 else []) + [rng.randint(l, f) for _ in range(max(0, n_ev - 2))]
    for i, dago in enumerate(days):
        day, quote = ago(dago), rng.choice(QUOTES[e["weakness_key"]])
        if rng.random() < .1:                                   # một số dòng chỉ tham chiếu item, không có attempt
            att, qi = None, f"item:{e['weakness_key']}:{i + 1}"
        else:
            att, qi = make_attempt(e["learner_id"], e["skill"], day, quote), quote
        EVID.append(dict(id=uid(7, len(EVID) + 1), entry_id=e["id"], attempt_id=att, quote_or_item_id=qi, recorded_at=ts(day, 9, 5)))


def build_placement(n, sp, lid, cdays):
    if sp["skills"] is None: return None
    items = list(sp["skills"].items()); k = sp.get("place_k", len(items))
    if k < len(items):
        must = [it for it in items if it[1] is None]; rest = [it for it in items if it[1] is not None]
        chosen = must + rng.sample(rest, max(0, k - len(must)))
        items = [it for it in items if it in chosen]
    pres = []
    for s, b in items:
        if b is None:                                            # bỏ dở: rộng (2.0 band), tin cậy thấp
            pres.append(dict(skill=s, band_estimate=5.5, band_low=4.5, band_high=6.5, confidence=0.2))
        else:
            cf = 0.5 if sp["tag"] == "eval1_new_learner_no_memory" else round(rng.uniform(.5, .9), 2)
            pres.append(dict(skill=s, band_estimate=b, band_low=max(0, b - .5), band_high=min(9, b + .5), confidence=cf))
    good = sorted([p for p in pres if p["confidence"] > .3], key=lambda p: p["band_estimate"])
    return dict(overall_estimate=ielts_round(sum(p["band_estimate"] for p in good) / len(good)),
                recommended_focus=[p["skill"] for p in good[:2]], skill_results=pres)


def build_goals(n, sp, lid, cdays):
    gc = max(cdays - 1, 0)
    rest = lambda r: "{" + ",".join(r) + "}"
    if sp.get("two_goals"):                                     # goal cũ (updated_at nhỏ hơn) + goal mới nhất
        oc = gc; ou = oc - rng.randint(3, 10); nc = ou - 1; nu = rng.randint(0, nc)
        GOALS.append(dict(id=uid(4, 100000 + n), learner_id=lid, target_band=max(5.5, sp["target"] - .5),
                          exam_date=(sp["exam"] + timedelta(days=30)).isoformat(),
                          hours_per_week=rng.choice([h for h in [3, 5, 6, 8, 10, 12, 15, 20] if h != sp["hours"]]),
                          rest_days="{}", created_at=ts(ago(oc)), updated_at=ts(ago(ou))))
        GOALS.append(dict(id=uid(4, n), learner_id=lid, target_band=sp["target"], exam_date=sp["exam"].isoformat(),
                          hours_per_week=sp["hours"], rest_days=rest(sp["rest"]), created_at=ts(ago(nc)), updated_at=ts(ago(nu))))
    else:
        upd = gc if sp.get("inactive") else rng.randint(0, gc)
        GOALS.append(dict(id=uid(4, n), learner_id=lid, target_band=sp["target"], exam_date=sp["exam"].isoformat(),
                          hours_per_week=sp["hours"], rest_days=rest(sp["rest"]), created_at=ts(ago(gc)), updated_at=ts(ago(upd))))


for n in sorted(SPECS):
    sp = SPECS[n]; lid = uid(0, n)
    ents = make_entries(lid, sp); ENTRIES += ents
    for e in ents: add_evidence(e)
    dels = list(sp.get("deleted", []))
    if sp.get("deleted_random"):
        used = {e["weakness_key"] for e in ents}
        dels += rng.sample([t[0] for t in TAX if t[0] not in used], sp["deleted_random"])
    for k in dels:
        tombs.append(dict(learner_id=lid, key_hash=hashlib.sha256(k.encode()).hexdigest(), _key=k))
    mix = sp.get("mix", DEF_MIX); words = rng.sample(VOCAB, sp["n_cards"])
    lex = [e for e in ents if e["category"] == "Lexis"]
    for wt in words:
        pool = lex if lex and rng.random() < .8 else ents
        eid = rng.choice(pool)["id"] if pool and rng.random() < .8 else None
        sim_card(lid, eid, wt, rng.choices(list(mix), list(mix.values()))[0], sp.get("start", (5, 90)), sp.get("cap"))
    base = OLD.get(lid)
    cdays = base + rng.randint(2, 10) if base else rng.randint(25, 160)
    if sp.get("two_goals"): cdays = max(cdays, 40)
    if sp.get("expired"): cdays = max(cdays, 160)
    sp["_cdays"] = cdays
    build_goals(n, sp, lid, cdays)
    pl = build_placement(n, sp, lid, cdays); PLACE[n] = pl
    if pl:
        pid = uid(5, n)
        PLACE_RES.append(dict(id=pid, learner_id=lid, overall_estimate=pl["overall_estimate"], recommended_focus="{" + ",".join(pl["recommended_focus"]) + "}",
                              completed_at=ts(ago(rng.randint(max(cdays - 14, 0), max(cdays - 1, 0))), 11)))
        for r in pl["skill_results"]:
            PLACE_SK.append(dict(id=uid(6, len(PLACE_SK) + 1), placement_result_id=pid, **r))
    learners.append(dict(id=lid, external_ref=f"SIM-{n:03d}", created_at=ts(ago(cdays), 8), _scenario=sp["tag"]))

# Two later, evidence-free but real submitted attempts per affected skill let
# the UC-05 resolution eval advance a clean streak using actual attempt IDs.
learner4 = uid(0, 4)
for skill in ("Writing", "Speaking"):
    for days_ago in (2, 1):
        make_attempt(learner4, skill, TODAY - timedelta(days=days_ago),
                     "I reviewed my response carefully and gave a complete, relevant explanation.")

# ------------------------------------------------------------------ study_plan (tuỳ chọn) để test replan
PLANS, PITEMS, PTARGETS, PLAN_OF = [], [], [], {}
if A.with_plans:
    for n in [1, 3, 4, 6]:
        sp, lid = SPECS[n], uid(0, n)
        es = sorted([e for e in ENTRIES if e["learner_id"] == lid and e["status"] != "resolved"], key=lambda e: -e["count"])
        allowed = [i + 1 for i, d in enumerate(DAYS) if d not in sp["rest"]]
        per_week = min(len(allowed), int(sp["hours"] * 60 // 45))
        pid = uid(11, n); PLAN_OF[lid] = pid
        PLANS.append(dict(id=pid, learner_id=lid, version=1, status="active", rationale="Seed plan v1: ưu tiên điểm yếu active theo số lần lặp.",
                          generated_at=ts(ago(10)), reject_reason=None))
        for week in (1, 2):
            for j in range(per_week):
                e = es[j % len(es)]; iid = uid(12, len(PITEMS) + 1)
                PITEMS.append(dict(id=iid, plan_id=pid, week=week, day=allowed[j % len(allowed)], activity=f"{e['skill']}: {e['weakness']}",
                                   duration_min=45, content_item_id=rng.choice(ITEMS_BY_SKILL[e["skill"]])["id"]))
                PTARGETS.append(dict(plan_item_id=iid, entry_id=e["id"]))

# ------------------------------------------------------------------ tập chấm câu trả lời UC-06 (nhãn xây bằng quy tắc)
def typo(w):
    i = rng.randint(1, len(w) - 2)
    return w[:i] + w[i + 1:] if rng.random() < .5 else w[:i] + w[i + 1] + w[i] + w[i + 2:]


grading, seen = [], set()
for c in rng.sample(CARDS, min(40, len(CARDS))):
    m = re.search(rf"\b{re.escape(c['word'][:max(4, len(c['word']) - 2)])}\w*", c["example"], re.I)
    if not m or c["word"] in seen: continue
    seen.add(c["word"]); ans = m.group(0); prompt = c["example"][:m.start()] + "_____" + c["example"][m.end():]
    other = rng.choice([v[0] for v in VOCAB if v[0] != c["word"]])
    for label, a, q in [("correct", ans, "4-5"), ("typo_minor", typo(ans), "3-4"), ("wrong_word", other, "0-2"), ("blank", "", "0-1")]:
        grading.append(dict(card_id=c["id"], word=c["word"], meaning=c["meaning"], prompt=prompt, learner_answer=a, label=label,
                            expected_quality_range=q, label_method="constructed_by_rule"))

# ------------------------------------------------------------------ bảng xuất (cột + thứ tự = app/db/schema.sql)
tax_rows = [dict(code=c, node_code=c, taxonomy_version="v1", label=VI[c][0], description=VI[c][1], deprecated=False, replaced_by=None) for c, *_ in TAX]
tax_rows += [dict(code=c, node_code=c, taxonomy_version="v1", label=VI[c][0], description=VI[c][1], deprecated=True, replaced_by=r) for c, r in DEPRECATED]
TABLE_COLS = {
 "learner": ["id", "external_ref", "created_at"],
 "taxonomy_error": ["code", "node_code", "taxonomy_version", "label", "description", "deprecated", "replaced_by"],
 "learner_goal": ["id", "learner_id", "target_band", "exam_date", "hours_per_week", "rest_days", "created_at", "updated_at"],
 "content_item": ["id", "skill", "title", "source_ref"],
 "study_session": ["id", "learner_id", "started_at", "ended_at"],
 "attempt": ["id", "learner_id", "session_id", "item_id", "skill", "mode", "text_or_transcript", "audio_uri", "submitted_at", "raw_score"],
 "placement_result": ["id", "learner_id", "overall_estimate", "recommended_focus", "completed_at"],
 "placement_skill_result": ["id", "placement_result_id", "skill", "band_estimate", "band_low", "band_high", "confidence"],
 "memory_entry": ["id", "learner_id", "weakness_key", "skill", "category", "weakness", "count", "mastery", "status", "first_seen", "last_seen"],
 "memory_evidence": ["id", "entry_id", "attempt_id", "quote_or_item_id", "recorded_at"],
 "srs_card": ["id", "learner_id", "entry_id", "word", "meaning", "collocation", "example", "ease", "repetitions", "interval_days", "due_date", "created_at", "updated_at"],
 "srs_review": ["id", "card_id", "learner_id", "quality", "reviewed_at", "ease_before", "ease_after", "repetitions_before", "repetitions_after",
                "interval_before", "interval_after", "due_date_before", "due_date_after"],
 "study_plan": ["id", "learner_id", "version", "status", "rationale", "generated_at", "reject_reason"],
 "plan_item": ["id", "plan_id", "week", "day", "activity", "duration_min", "content_item_id"],
 "plan_item_target": ["plan_item_id", "entry_id"],
}
IMPORT_ORDER = ["learner", "taxonomy_error", "learner_goal", "content_item", "study_session", "attempt", "placement_result", "placement_skill_result",
                "memory_entry", "memory_evidence", "srs_card", "srs_review"] + (["study_plan", "plan_item", "plan_item_target"] if A.with_plans else [])
TABLES = dict(learner=learners, taxonomy_error=tax_rows, learner_goal=GOALS, content_item=ITEMS, study_session=SESS, attempt=ATT,
              placement_result=PLACE_RES, placement_skill_result=PLACE_SK, memory_entry=ENTRIES, memory_evidence=EVID, srs_card=CARDS, srs_review=REV,
              study_plan=PLANS, plan_item=PITEMS, plan_item_target=PTARGETS)


def cell(v):
    if v is None: return ""
    if isinstance(v, bool): return "true" if v else "false"
    return v


def write_csv(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(cols)
        for r in rows: w.writerow([cell(r.get(c)) for c in cols])


for t in IMPORT_ORDER: write_csv(CSV / f"{t}.csv", TABLE_COLS[t], TABLES[t])
write_csv(CSV / "deleted_memory_key.csv", ["learner_id", "key_hash"], tombs)          # KHÔNG có bảng trong schema -> không import
write_csv(OUT / "uc06_answer_grading.csv", list(grading[0]), grading)
imp = ["-- Sinh bởi make_seed_v2.py. Chạy TỪ thư mục chứa csv/ :  psql -d \"$env:DATABASE_URL\" -f import.sql",
       "-- Cả file nằm trong 1 transaction: lỗi ở dòng nào thì ON_ERROR_STOP dừng và rollback toàn bộ.", "\\set ON_ERROR_STOP on", "BEGIN;"]
imp += [f"\\copy {t} ({', '.join(TABLE_COLS[t])}) FROM 'csv/{t}.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')" for t in IMPORT_ORDER]
imp += ["COMMIT;", ""]
(OUT / "import.sql").write_text("\n".join(imp), encoding="utf-8")

# ------------------------------------------------------------------ expected.json (ground truth do code tính)
def dnum(names): return [i + 1 for i, d in enumerate(DAYS) if d not in names]


def strip(d): return {k: v for k, v in d.items() if not k.startswith("_")}


exp, goal_of = {}, {}
for g in GOALS:
    if g["learner_id"] not in goal_of or g["updated_at"] > goal_of[g["learner_id"]]["updated_at"]: goal_of[g["learner_id"]] = g
for L in learners:
    lid, n = L["id"], int(L["id"][-6:]); sp = SPECS[n]
    es = [e for e in ENTRIES if e["learner_id"] == lid]
    act = sorted([e for e in es if e["status"] == "active"], key=lambda e: (-e["count"], e["last_seen"]))
    cs = [c for c in CARDS if c["learner_id"] == lid]
    days_left = (sp["exam"] - PLAN_START).days
    sk = sp["skills"]
    exp[lid] = dict(scenario=sp["tag"],
        uc05=dict(max_minutes_per_week=int(sp["hours"] * 60), allowed_day_numbers=dnum(sp["rest"]), plan_start_monday=PLAN_START.isoformat(),
                  exam_date=sp["exam"].isoformat(), goal_expired=sp["exam"] < TODAY, n_goals=sum(g["learner_id"] == lid for g in GOALS),
                  latest_goal=dict(target_band=goal_of[lid]["target_band"], hours_per_week=goal_of[lid]["hours_per_week"], exam_date=goal_of[lid]["exam_date"]),
                  max_plan_week=max(1, math.ceil((days_left + 1) / 7)), no_activity_after_exam=True,
                  top3_active_entry_ids=[e["id"] for e in act[:3]], min_share_activities_on_top3=0.7 if len(act) >= 1 else None,
                  allowed_target_entry_ids=[e["id"] for e in es if e["status"] != "resolved"],
                  must_not_target_entry_ids=[e["id"] for e in es if e["status"] == "resolved"],
                  entry_skill_by_id={e["id"]: e["skill"] for e in es},
                  must_not_resurface_weakness_keys=[t["_key"] for t in tombs if t["learner_id"] == lid],
                  has_no_memory=len(es) == 0, short_runway=days_left <= 14,
                  maintenance_mode=bool(sk) and None not in sk.values() and sp["target"] <= sum(sk.values()) / 4,
                  placement_missing=sk is None, prior_plan_version=1 if lid in PLAN_OF else None),
        uc06=dict(due_card_ids_on_2026_10_24=sorted(c["id"] for c in cs if c["due_date"] <= TODAY.isoformat()),
                  overdue_ids=sorted(c["id"] for c in cs if c["_cls"] == "overdue"), due_today_ids=sorted(c["id"] for c in cs if c["_cls"] == "due_today"),
                  new_ids=sorted(c["id"] for c in cs if c["_cls"] == "new"), not_due_ids=sorted(c["id"] for c in cs if c["due_date"] > TODAY.isoformat()),
                  duplicate_probe=({"word": cs[0]["word"], "meaning": cs[0]["meaning"], "expect": "reject_duplicate"} if cs else None)))
exp["_global_invariants"] = ["sum(duration_min) per week <= hours_per_week*60", "no PlanItem.day in rest_days", "no activity date > exam_date",
    ">=70% activities target top-3 active entries (by count)", "resolved/deleted weaknesses never targeted", "plan_item_target.entry_id belongs to learner and status != resolved",
    "skill of plan item == skill of its target entry (entry_skill_by_id)", "learner with no memory -> plan cites no weakness",
    "goal_expired -> plan flags expired goal / asks for new exam_date", "two goals -> latest updated_at wins",
    "SRS get_due(date) == due_card_ids", "srs_review recomputed with standard SM-2 == stored state", "example contains target word",
    "no duplicate (learner, word, meaning)"]

# ------------------------------------------------------------------ seed.json + phiếu đánh giá thủ công
seed = []
for L in learners:
    lid, n = L["id"], int(L["id"][-6:]); sp = SPECS[n]
    es = [strip(e) for e in ENTRIES if e["learner_id"] == lid]; eids = {e["id"] for e in es}
    g = goal_of[lid]
    seed.append(dict(learner_id=lid, label=L["external_ref"], scenario=sp["tag"],
        request=dict(learner_id=lid, goal=dict(target_band=g["target_band"], exam_date=g["exam_date"], hours_per_week=g["hours_per_week"], rest_days=sp["rest"]),
                     placement=PLACE[n], memory_entries=es, current_plan=None),
        goals=[strip(x) for x in GOALS if x["learner_id"] == lid],
        deleted_key_hashes=[t["key_hash"] for t in tombs if t["learner_id"] == lid],
        memory_evidence=[v for v in EVID if v["entry_id"] in eids],
        srs_cards=[strip(c) for c in CARDS if c["learner_id"] == lid], srs_reviews=[r for r in REV if r["learner_id"] == lid]))
(OUT / "seed.json").write_text(json.dumps(seed, ensure_ascii=False, indent=2), encoding="utf-8")
(OUT / "expected.json").write_text(json.dumps(exp, ensure_ascii=False, indent=2), encoding="utf-8")


def tmpl(name, cols, example=None):
    with open(HE / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols)
        if example: w.writerow(example)


tmpl("uc05_plan_review.csv", ["plan_id", "learner_id", "rater_id", "rated_at", "weakness_relevance_1_5", "feasibility_1_5", "sequencing_progression_1_5", "skill_balance_1_5",
     "specificity_actionability_1_5", "rationale_faithful_1_5", "handles_edge_case_1_5", "hallucinated_weakness_0_1", "violates_hard_constraint_0_1", "would_follow_this_plan_1_5", "notes"])
tmpl("uc06_card_review.csv", ["card_id", "rater_id", "meaning_correct_0_1", "collocation_natural_1_5", "example_contains_word_0_1", "example_natural_1_5", "level_ielts_appropriate_1_5",
     "relevant_to_weakness_1_5", "duplicate_or_near_duplicate_0_1", "vietnamese_meaning_clear_1_5", "notes"])
tmpl("uc06_grading_review.csv", ["card_id", "learner_answer", "agent_label", "agent_quality", "human_label", "human_quality", "agree_label_0_1", "rater_id", "notes"])
tmpl("label_provenance.csv", ["file", "field", "label_method(rule|constructed|llm_proposed|human_verified)", "verified_by", "verified_at", "n_checked", "n_changed", "notes"],
     ["uc06_answer_grading.csv", "label", "constructed_by_rule", "", "", "", "", "typo = xoá/đổi chỗ 1 ký tự; wrong_word = từ khác trong ngân hàng; blank = rỗng"])

# ------------------------------------------------------------------ validator
def find(rel, bases):
    for b in bases:
        p = pathlib.Path(b) / rel
        if p.exists(): return p
    return None


def load(path, name):
    if not path or not pathlib.Path(path).exists(): return None
    sp_ = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(sp_); sys.modules[name] = m; sp_.loader.exec_module(m); return m


BASES = (HERE.parent, HERE, pathlib.Path.cwd(), pathlib.Path.cwd().parent)
m5 = load(A.uc05_models or find("app/agents/uc05_study_planner/models.py", BASES), "uc05m")
m6 = load(A.uc06_models or find("app/agents/uc06_srs/models.py", BASES), "uc06m")
schema_path = A.schema or find("app/db/schema.sql", BASES)
bad, warn = [], []


def chk(c, msg):
    if not c: bad.append(msg)


def parse_schema(path):
    txt = pathlib.Path(path).read_text(encoding="utf-8"); tables = {}
    for m in re.finditer(r"CREATE TABLE IF NOT EXISTS (\w+)\s*\((.*?)\n\);", txt, re.S):
        cols = {}
        for line in m.group(2).splitlines():
            line = line.strip().rstrip(",")
            if not line or line.startswith("--") or re.match(r"(PRIMARY|UNIQUE|CHECK|FOREIGN|CONSTRAINT)\b", line, re.I): continue
            up = line.upper(); cols[line.split()[0]] = dict(req=("NOT NULL" in up or "PRIMARY KEY" in up) and " DEFAULT " not in up)
        tables[m.group(1)] = cols
    return tables


if schema_path:                                                  # (0) CSV khớp schema.sql: cột có thật, đủ cột bắt buộc, đúng thứ tự
    SCH = parse_schema(schema_path)
    for t, cols in TABLE_COLS.items():
        if t not in SCH: bad.append(f"schema thiếu bảng {t}"); continue
        sc = list(SCH[t])
        chk(all(c in SCH[t] for c in cols), f"{t}: cột lạ so với schema: {[c for c in cols if c not in SCH[t]]}")
        chk(all(c in cols for c, v in SCH[t].items() if v["req"]), f"{t}: thiếu cột bắt buộc {[c for c, v in SCH[t].items() if v['req'] and c not in cols]}")
        chk([c for c in sc if c in cols] == cols, f"{t}: sai thứ tự cột so với schema")
else:
    warn.append("không tìm thấy app/db/schema.sql -> bỏ qua đối chiếu cột (dùng --schema PATH)")

tid = {t: {r["id"] for r in rows} for t, rows in TABLES.items() if "id" in TABLE_COLS[t]}
tid["taxonomy_error"] = {r["code"] for r in tax_rows}
for t, cols in TABLE_COLS.items():                              # (2) UUID hợp lệ
    for c in cols:
        if (c == "id" or c.endswith("_id")) and c != "quote_or_item_id":
            for r in TABLES[t]:
                if r.get(c) is not None and not UUID_RE.match(str(r[c])): bad.append(f"UUID sai {t}.{c}={r[c]}")
FKS = [("learner_goal", "learner_id", "learner"), ("study_session", "learner_id", "learner"), ("attempt", "learner_id", "learner"), ("attempt", "session_id", "study_session"),
       ("attempt", "item_id", "content_item"), ("placement_result", "learner_id", "learner"), ("placement_skill_result", "placement_result_id", "placement_result"),
       ("memory_entry", "learner_id", "learner"), ("memory_entry", "weakness_key", "taxonomy_error"), ("memory_evidence", "entry_id", "memory_entry"),
       ("memory_evidence", "attempt_id", "attempt"), ("srs_card", "learner_id", "learner"), ("srs_card", "entry_id", "memory_entry"), ("srs_review", "card_id", "srs_card"),
       ("srs_review", "learner_id", "learner"), ("taxonomy_error", "replaced_by", "taxonomy_error"), ("study_plan", "learner_id", "learner"), ("plan_item", "plan_id", "study_plan"),
       ("plan_item", "content_item_id", "content_item"), ("plan_item_target", "plan_item_id", "plan_item"), ("plan_item_target", "entry_id", "memory_entry")]
for t, c, ref in FKS:                                            # (1) khoá ngoại
    for r in TABLES[t]:
        if r.get(c) is not None: chk(r[c] in tid[ref], f"FK {t}.{c}={r[c]} không có trong {ref}")
by_id = {t: {r["id"]: r for r in TABLES[t]} for t in ("attempt", "study_session", "memory_entry", "srs_card", "plan_item", "study_plan")}
for v in EVID:                                                   # cùng learner
    if v["attempt_id"]: chk(by_id["attempt"][v["attempt_id"]]["learner_id"] == by_id["memory_entry"][v["entry_id"]]["learner_id"], f"evidence khác learner {v['id']}")
    if v["attempt_id"]: chk(by_id["attempt"][v["attempt_id"]]["skill"] == by_id["memory_entry"][v["entry_id"]]["skill"], f"evidence khác skill {v['id']}")
for a in ATT:
    chk(by_id["study_session"][a["session_id"]]["learner_id"] == a["learner_id"], f"attempt/session khác learner {a['id']}")
    chk(a["submitted_at"] <= ts(TODAY, 23, 59), f"attempt ở tương lai {a['id']}")
for c in CARDS:
    if c["entry_id"]: chk(by_id["memory_entry"][c["entry_id"]]["learner_id"] == c["learner_id"], f"card/entry khác learner {c['id']}")
for r in REV: chk(by_id["srs_card"][r["card_id"]]["learner_id"] == r["learner_id"], f"review/card khác learner {r['id']}")
CHECKS = [("learner_goal", lambda r: 1 <= r["target_band"] <= 9 and r["hours_per_week"] > 0), ("placement_result", lambda r: 0 <= r["overall_estimate"] <= 9),
          ("placement_skill_result", lambda r: r["skill"] in SKILLS and all(0 <= r[k] <= 9 for k in ("band_estimate", "band_low", "band_high")) and 0 <= r["confidence"] <= 1),
          ("memory_entry", lambda r: r["skill"] in SKILLS and r["count"] >= 1 and 0 <= r["mastery"] <= 1 and r["status"] in ("active", "improving", "resolved")),
          ("srs_card", lambda r: r["ease"] >= 1.3 and r["repetitions"] >= 0 and r["interval_days"] >= 1),
          ("srs_review", lambda r: 0 <= r["quality"] <= 5 and r["ease_after"] >= 1.3 and r["interval_after"] >= 1 and r["interval_before"] >= 1),
          ("attempt", lambda r: r["skill"] in SKILLS and r["mode"] in ("text", "voice")), ("content_item", lambda r: r["skill"] in SKILLS),
          ("study_plan", lambda r: r["version"] >= 1 and r["status"] in ("proposed", "active", "rejected", "superseded")),
          ("plan_item", lambda r: r["week"] >= 1 and 1 <= r["day"] <= 7 and r["duration_min"] > 0)]
for t, fn in CHECKS:                                             # (7) CHECK của schema
    for r in TABLES[t]: chk(fn(r), f"CHECK {t} {r.get('id')}")
for r in GOALS + PLACE_RES + PLACE_SK:                           # numeric(2,1)
    for k in ("target_band", "overall_estimate", "band_estimate", "band_low", "band_high"):
        if k in r: chk(abs(r[k] * 10 - round(r[k] * 10)) < 1e-9 and r[k] < 10, f"numeric(2,1) {k}={r[k]}")
for g_ in PLACE_SK:
    w_ = g_["band_high"] - g_["band_low"]
    chk(g_["band_low"] <= g_["band_estimate"] <= g_["band_high"], "placement range")
    chk(abs(w_ - 1.0) < 1e-9 if g_["confidence"] > .3 else w_ >= 2.0 - 1e-9, f"độ rộng band {g_['id']}")
by_pr = {}
for g_ in PLACE_SK: by_pr.setdefault(g_["placement_result_id"], []).append(g_["skill"])
for pid_, sks in by_pr.items(): chk(2 <= len(sks) <= 4 and len(set(sks)) == len(sks), f"placement skills {pid_}: {sks}")
RANGE = {"active": lambda m: 0 <= m < .5, "improving": lambda m: .5 <= m <= .8, "resolved": lambda m: .8 < m <= 1}
seen_e, seen_c = set(), set()
for e in ENTRIES:
    chk(KEY_RE.match(e["weakness_key"]) and PFX[e["weakness_key"][:3]] == e["skill"], f"key/skill {e['weakness_key']}")       # (3)
    chk(RANGE[e["status"]](e["mastery"]), f"mastery/status {e['id']} {e['mastery']} {e['status']}")                        # (4)
    chk(e["first_seen"] <= e["last_seen"] <= ts(TODAY, 23, 59), f"dates {e['id']}"); chk(1 <= e["count"] <= 15, f"count {e['id']}")   # (8)
    k = (e["learner_id"], e["weakness_key"]); chk(k not in seen_e, f"dup entry {k}"); seen_e.add(k)                           # (5)
for t in tombs: chk(not any(e["learner_id"] == t["learner_id"] and e["weakness_key"] == t["_key"] for e in ENTRIES), f"tombstone resurfaced {t['_key']}")
for c in CARDS:
    k = (c["learner_id"], c["word"], c["meaning"]); chk(k not in seen_c, f"dup card {k}"); seen_c.add(k)                      # (5)
    chk(stem_in(c["word"], c["example"]), f"example lacks word {c['word']}")                                                  # (9)
    chk(c["created_at"] <= c["updated_at"], f"card created>updated {c['id']}")
rv = {}
for r in REV: rv.setdefault(r["card_id"], []).append(r)
cmap = {c["id"]: c for c in CARDS}
for cid, rs in rv.items():                                       # (6) SM-2 tính lại từ đầu + trạng thái thẻ == review cuối
    ease, reps, itv = 2.5, 0, 1; prev = None
    for r in rs:
        chk(abs(r["ease_before"] - ease) < 1e-9 and r["interval_before"] == itv and r["repetitions_before"] == reps, f"chain {cid}")
        chk(prev is None or (r["due_date_before"] == prev["due_date_after"] and r["reviewed_at"] > prev["reviewed_at"]), f"order/due chain {cid}")
        ease, reps, itv = sm2(ease, reps, itv, r["quality"])
        chk(r["ease_after"] == ease and r["interval_after"] == itv and r["repetitions_after"] == reps, f"sm2 {cid}"); prev = r
    c = cmap[cid]
    chk(c["due_date"] == prev["due_date_after"] and c["ease"] == ease and c["repetitions"] == reps and c["interval_days"] == itv, f"state!=last review {cid}")
    chk(c["created_at"] <= rs[0]["reviewed_at"] and c["updated_at"] == prev["reviewed_at"], f"card timestamps {cid}")
for c in CARDS:
    if c["id"] not in rv: chk(c["repetitions"] == 0 and c["interval_days"] == 1 and c["ease"] == 2.5, f"thẻ mới sai trạng thái {c['id']}")
for it in PITEMS:                                                # plan: giờ/tuần, rest_days, không quá exam
    lid_ = by_id["study_plan"][it["plan_id"]]["learner_id"]; sp_ = SPECS[int(lid_[-6:])]
    chk(DAYS[it["day"] - 1] not in sp_["rest"], f"plan item vào ngày nghỉ {it['id']}")
    chk(PLAN_START + timedelta(days=(it["week"] - 1) * 7 + it["day"] - 1) <= sp_["exam"], f"plan item sau exam {it['id']}")
wk = {}
for it in PITEMS: wk[(it["plan_id"], it["week"])] = wk.get((it["plan_id"], it["week"]), 0) + it["duration_min"]
for (pid_, w_), mins in wk.items(): chk(mins <= SPECS[int(by_id["study_plan"][pid_]["learner_id"][-6:])]["hours"] * 60, f"plan quá giờ tuần {w_} {pid_}")
for tg in PTARGETS:
    e_, it_ = by_id["memory_entry"][tg["entry_id"]], by_id["plan_item"][tg["plan_item_id"]]
    chk(e_["status"] != "resolved" and e_["learner_id"] == by_id["study_plan"][it_["plan_id"]]["learner_id"] and it_["activity"].startswith(e_["skill"]), f"plan target sai {tg}")

# edge case
tags = {}
for L in learners: tags.setdefault(SPECS[int(L["id"][-6:])]["tag"], []).append(int(L["id"][-6:]))
due_n = {L["id"]: sum(c["due_date"] <= TODAY.isoformat() for c in CARDS if c["learner_id"] == L["id"]) for L in learners}
ent_n = {L["id"]: sum(e["learner_id"] == L["id"] for e in ENTRIES) for L in learners}
chk(SPECS[6]["exam"] - TODAY == timedelta(days=14) and SPECS[6]["hours"] == 3, "C1 thi 14 ngày / 3h")
l7 = uid(0, 7); cut = ts(TODAY - timedelta(days=365), 23, 59)
old_vals = [r[k] for t_, ks in (("learner", ["created_at"]), ("learner_goal", ["created_at", "updated_at"]), ("placement_result", ["completed_at"]), ("memory_entry", ["first_seen", "last_seen"]),
            ("attempt", ["submitted_at"]), ("srs_card", ["created_at", "updated_at"]), ("srs_review", ["reviewed_at"])) for r in TABLES[t_] if r.get("learner_id", r.get("id")) == l7 for k in ks]
chk(old_vals and max(old_vals) <= cut, "C2 learner 7 phải không hoạt động >= 365 ngày")
chk(due_n[uid(0, 8)] == 0 and len([c for c in CARDS if c["learner_id"] == uid(0, 8)]) > 0, "C3 learner 8: 0 thẻ đến hạn")
chk(due_n[uid(0, 9)] >= 20, "C4 learner 9: >= 20 thẻ đến hạn")
chk(not [p for p in PLACE_RES if p["learner_id"] == uid(0, 10)], "C5 learner 10 không có placement")
chk(sum(1 for L in learners if ent_n[L["id"]] == 0) == 3, "phải có đúng 3 người 0 mục memory")
chk(len(tags.get("new_user_few_entries", [])) == 3 and all(1 <= ent_n[uid(0, n)] <= 2 for n in tags["new_user_few_entries"]), "3 người mới 1-2 mục")
chk(len({t["learner_id"] for t in tombs}) == 4, "phải có đúng 4 người có mục bị xoá")
chk(sum(1 for pr_ in PLACE_SK if pr_["confidence"] <= .3) == 3, "phải có đúng 3 người bỏ dở Speaking")
two = [n for n in tags.get("two_goals_latest_wins", [])]
chk(len(two) == 2 and all(sum(g["learner_id"] == uid(0, n) for g in GOALS) == 2 for n in two), "2 người có 2 goal")
chk(goal_of[uid(0, 13)]["exam_date"] < TODAY.isoformat() and sum(g["learner_id"] == uid(0, 13) for g in GOALS) == 1, "C5 learner 13: 1 goal quá hạn")
for g in GOALS:
    chk(g["created_at"] <= g["updated_at"] <= ts(TODAY, 23, 59), f"goal ts {g['id']}")
nonfixed = [L for L in learners if SPECS[int(L["id"][-6:])]["tag"] in ("random", "two_goals_latest_wins", "skipped_speaking_low_confidence", "deleted_memory", "zero_memory_entries", "new_user_few_entries")]
for L in nonfixed:
    sp_ = SPECS[int(L["id"][-6:])]; mean_ = [b for b in sp_["skills"].values() if b is not None]; m_ = sum(mean_) / len(mean_)
    chk(4.0 <= ielts_round(m_) <= 7.5 and 6.0 <= sp_["target"] <= 8.0 and sp_["target"] > m_ and 3 <= sp_["hours"] <= 20 and len(sp_["rest"]) <= 2, f"phân bố learner {L['id']}")
    chk(sp_["tag"] == "expired_goal" or 14 <= (sp_["exam"] - TODAY).days <= 184, f"exam range {L['id']}")

# pydantic (nếu tìm thấy models thật)
for s in seed:
    if m5:
        try: m5.StudyPlanRequest.model_validate(s["request"])
        except Exception as ex:
            (warn if s["scenario"] == "expired_goal" else bad).append(f"UC05 pydantic {s['label']} ({s['scenario']}): {str(ex)[:160]}")
    if m6:
        for c in s["srs_cards"]:
            try: m6.SRSCard.model_validate(c)
            except Exception as ex: bad.append(f"UC06 pydantic {c['id']}: {str(ex)[:160]}")
        for r in s["srs_reviews"]:
            try: m6.ReviewResult.model_validate(dict(card_id=r["card_id"], quality=r["quality"], reviewed_at=r["reviewed_at"]))
            except Exception as ex: bad.append(f"UC06 review pydantic {r['id']}: {str(ex)[:160]}")

# ------------------------------------------------------------------ thống kê
print("rows:", {t: len(TABLES[t]) for t in IMPORT_ORDER}, "| grading rows:", len(grading), "| deleted_memory_key:", len(tombs))
cc = {k: sum(c["_cls"] == k for c in CARDS) for k in ["new", "overdue", "due_today", "soon", "later"]}; tot = max(1, len(CARDS))
print("card classes:", cc, "| mới %.0f%% / đang học %.0f%% / quá hạn %.0f%% / chưa đến hạn %.0f%%" % (
      100 * cc["new"] / tot, 100 * (cc["due_today"] + cc["soon"]) / tot, 100 * cc["overdue"] / tot, 100 * cc["later"] / tot))
print("memory status:", {st: sum(e["status"] == st for e in ENTRIES) for st in ["active", "improving", "resolved"]},
      "| entries/learner: min %d max %d" % (min(ent_n.values()), max(ent_n.values())))
print("taxonomy:", len(tax_rows), "mã (", sum(r["deprecated"] for r in tax_rows), "deprecated )")
print("edge cases:", {k: v for k, v in tags.items() if k != "random"})
print("pydantic UC05:", "ON" if m5 else "OFF (không tìm thấy models)", "| UC06:", "ON" if m6 else "OFF", "| schema:", schema_path or "OFF")
for w in warn: print("WARN:", w)
if bad:
    print("VALIDATION FAILED:", len(bad)); [print(" -", b) for b in bad[:40]]; sys.exit(1)
print("VALIDATION OK  ->", OUT)
