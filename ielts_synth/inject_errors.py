#!/usr/bin/env python3
"""Buoc B: chen loi co chu dich bang QUY TAC (khong dung LLM).

Buoc A (LLM) viet bai SACH. Module nay nhan bai sach + plan loi cua cell, tu chen loi va tra ve:
    new_texts : {key: van ban da chen loi}   (key=None cho Writing, key=answer id cho Speaking)
    errors    : [{"code", "snippet"}]  (Speaking co them "id")  -> dung dinh dang cu cua pipeline
    info      : thong ke (planned / injected / shortfall / unsupported)

Vi chinh code chen loi nen `snippet` luon la chuoi con CHINH XAC cua van ban cuoi -> khong con loi snippet,
adherence = so loi chen duoc / so loi trong plan.

Cach hoat dong: moi quy tac tra ve danh sach "site" (vi tri co the sua: start, end, chuoi moi).
Engine chon site khong chong lan cho tung ma loi (ma khan site duoc chon truoc), roi ap dung mot luot.

Dung doc lap:  python inject_errors.py   (chay demo)
"""
import collections
import random
import re
from dataclasses import dataclass
from typing import Optional

WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_PREV_RE = re.compile(r"([A-Za-z]+(?:'[A-Za-z]+)?) $")


# ======================================================================= co so ha tang
@dataclass
class Site:
    start: int
    end: int
    new: str
    snip: Optional[str] = None      # doan ngan nhat chua loi (phai la chuoi con cua `new`)
    prio: int = 0                   # 0 = quy tac chat, 1 = du phong (chi dung khi thieu site)
    key: object = None
    code: str = ""


def match_case(orig, new):
    if len(orig) > 1 and orig.isupper():
        return new.upper()
    if orig[:1].isupper():
        return new[:1].upper() + new[1:]
    return new


def lower_first(s):
    if s == "I" or s.startswith(("I ", "I'")):
        return s
    return s[:1].lower() + s[1:]


def mk(text, s, e, new, ctx=False, snip=None, prio=0):
    """Tao site. ctx=True: keo them tu dung truoc vao snippet de snippet it mo ho hon."""
    if ctx:
        pm = _PREV_RE.search(text, max(0, s - 40), s)
        if pm:
            new = f"{pm.group(1)} {new}"
            s = pm.start(1)
    return Site(s, e, new, snip if snip is not None else new, prio)


def _clash(a, b):
    if a.start == a.end and b.start == b.end:
        return a.start == b.start
    if a.start == a.end:
        return b.start < a.start < b.end
    if b.start == b.end:
        return a.start < b.start < a.end
    return a.start < b.end and b.start < a.end


# ======================================================================= tu vung dong tu
_IRREG = """
go goes went gone going
do does did done doing
have has had had having
make makes made made making
take takes took taken taking
give gives gave given giving
get gets got got getting
keep keeps kept kept keeping
rise rises rose risen rising
fall falls fell fallen falling
grow grows grew grown growing
begin begins began begun beginning
become becomes became become becoming
buy buys bought bought buying
bring brings brought brought bringing
think thinks thought thought thinking
know knows knew known knowing
see sees saw seen seeing
say says said said saying
tell tells told told telling
find finds found found finding
leave leaves left left leaving
lead leads led led leading
show shows showed shown showing
choose chooses chose chosen choosing
write writes wrote written writing
speak speaks spoke spoken speaking
spend spends spent spent spending
build builds built built building
teach teaches taught taught teaching
meet meets met met meeting
run runs ran run running
lose loses lost lost losing
win wins won won winning
pay pays paid paid paying
sell sells sold sold selling
send sends sent sent sending
hold holds held held holding
stand stands stood stood standing
understand understands understood understood understanding
eat eats ate eaten eating
drink drinks drank drunk drinking
drive drives drove driven driving
hear hears heard heard hearing
lend lends lent lent lending
"""
_REGULAR = """increase decrease reach remain change improve affect cause provide create use help need want like love
enjoy work live move play start stop learn study travel visit watch listen look call ask try depend rely focus consider
develop solve raise gain participate result benefit suffer arrive discuss mention wait consist contribute join borrow
reduce protect encourage reflect include suggest believe agree happen require allow prefer decide enable describe compare
continue support damage waste limit force fluctuate fail succeed complain apply carry worry stay plan drop admit offer
follow influence address tackle face pose answer invest spread share connect communicate educate exist"""
_DOUBLE = {"stop", "plan", "drop", "admit"}


def _regular_forms(b):
    if b.endswith("e"):
        past, ing, s3 = b + "d", b[:-1] + "ing", b + "s"
        if b.endswith(("ee", "ye", "oe")):
            ing = b + "ing"
    elif b.endswith("y") and b[-2] not in "aeiou":
        past, ing, s3 = b[:-1] + "ied", b + "ing", b[:-1] + "ies"
    elif b in _DOUBLE:
        past, ing, s3 = b + b[-1] + "ed", b + b[-1] + "ing", b + "s"
    else:
        past, ing = b + "ed", b + "ing"
        s3 = b + "es" if re.search(r"(s|x|z|ch|sh|o)$", b) else b + "s"
    return (s3, past, past, ing)


VERB_LEX = {}                       # base -> (3sg, past, pp, ing)
for _line in _IRREG.strip().splitlines():
    _b, *_f = _line.split()
    VERB_LEX[_b] = tuple(_f)
for _b in _REGULAR.split():
    VERB_LEX.setdefault(_b, _regular_forms(_b))

FORM_INDEX = {}                     # be mat chu -> (base, slot) ; slot 0 base,1 3sg,2 past,3 pp,4 ing
for _b, _f in VERB_LEX.items():
    _forms = (_b,) + _f
    for _i in (0, 1, 2, 4, 3):
        FORM_INDEX.setdefault(_forms[_i], (_b, _i))


def _form(base, i):
    return base if i == 0 else VERB_LEX[base][i - 1]


def V(old, rest, new_rest=None, new=None):
    """Nhom cap (dung, sai) cho moi bien the cua dong tu `old` (+ phan con lai `rest`)."""
    new = new or old
    nr = rest if new_rest is None else new_rest
    seen, group = set(), []
    for i in range(5):
        c, w = f"{_form(old, i)} {rest}".strip(), f"{_form(new, i)} {nr}".strip()
        if c not in seen and c != w:
            seen.add(c)
            group.append((c, w))
    return group


def P(c, w):
    return [(c, w)]


# ======================================================================= bang tra (nhom cap dung -> sai)
PREP_T = [
    V("depend", "on", "of"), V("depend", "on", ""), V("rely", "on", "in"), V("rely", "on", ""),
    V("focus", "on", "in"), V("focus", "on", ""), V("participate", "in", "on"), V("participate", "in", ""),
    V("result", "in", "to"), V("benefit", "from", "of"), V("suffer", "from", "of"), V("arrive", "at", "to"),
    V("pay", "attention to", "attention on"), V("pay", "attention to", "attention"),
    V("contribute", "to", "for"), V("lead", "to", "in"), V("listen", "to", ""), V("wait", "for", ""),
    V("look", "for", ""), V("think", "about", ""), V("consist", "of", ""), V("agree", "with", "to"),
    V("worry", "about", "for"),
    V("discuss", "", "about"), V("mention", "", "about"), V("affect", "", "to"), V("reach", "", "to"),
    P("on the other hand", "in the other hand"), P("at the end of", "in the end of"),
    P("in the future", "at the future"), P("at the same time", "in the same time"),
    P("in recent years", "at recent years"), P("in my opinion", "on my opinion"), P("in my view", "on my view"),
    P("according to", "according with"), P("because of", "because"), P("in addition to", "in addition of"),
    P("at the age of", "in the age of"), P("on average", "in average"), P("in general", "on general"),
    P("different from", "different with"), P("responsible for", "responsible of"),
    P("interested in", "interested on"), P("good at", "good in"), P("afraid of", "afraid from"),
    P("proud of", "proud about"), P("worried about", "worried for"), P("in the morning", "at the morning"),
    P("in the evening", "at the evening"), P("at night", "in night"), P("in contrast to", "in contrast of"),
]

COLL_T = [
    V("make", "a decision", new="do"), V("make", "decisions", new="do"), V("make", "a difference", new="do"),
    V("make", "progress", new="do"), V("make", "money", new="do"), V("make", "an effort", new="do"),
    V("make", "a mistake", new="do"), V("make", "a contribution", new="do"), V("make", "sure", new="do"),
    V("make", "a living", new="do"), V("make", "a plan", new="do"),
    V("do", "research", new="make"), V("do", "homework", new="make"), V("do", "exercise", new="make"),
    V("do", "business", new="make"), V("do", "damage", new="make"), V("do", "harm", new="make"),
    V("play", "a role", "a role", "do"), V("play", "an important role", "an important role", "do"),
    V("play", "a key role", "a key role", "do"), V("play", "a vital role", "a vital role", "do"),
    V("play", "a major role", "a major role", "do"), V("play", "a crucial role", "a crucial role", "do"),
    V("play", "a significant role", "a significant role", "do"),
    V("have", "an impact on", "an impact on", "do"), V("have", "an effect on", "an effect on", "make"),
    V("have", "an influence on", "an influence on", "do"), V("have", "a conversation", "a conversation", "make"),
    V("take", "part in", "part in", "do"), V("take", "advantage of", "advantage of", "get"),
    V("take", "action", "action", "do"), V("take", "place", "place", "make"),
    V("gain", "experience", "experience", "get"), V("keep", "in touch", "in touch", "hold"),
    P("heavy traffic", "big traffic"), P("heavy rain", "big rain"), P("fast food", "quick food"),
    P("a great deal of", "a big deal of"), P("a large number of", "a lot number of"),
    P("a wide range of", "a big range of"), P("sharp rise", "strong rise"), P("sharp increase", "strong increase"),
    P("significant increase", "important increase"), P("slight increase", "light increase"),
    P("slight decline", "light decline"), P("dramatic increase", "dramatic raise"),
    P("steady growth", "stable growth"), P("strong evidence", "big evidence"),
    P("high percentage", "big percentage"), P("quality of life", "level of life"),
    V("cause", "damage", "damage", "make"), V("cause", "harm", "harm", "make"),
    V("make", "friends", "friends", "get"), V("make", "use of", "use of", "do"),
    V("give", "an opinion", "an opinion", "say"), V("reach", "a conclusion", "a conclusion", "arrive"),
    P("serious problem", "big problem"), P("serious consequences", "big consequences"),
    P("great impact", "big impact"), P("positive impact", "good impact"), P("negative impact", "bad impact"),
    P("high salary", "big salary"), P("strong opinion", "big opinion"), P("a good habit", "a nice habit"),
    P("a bad habit", "a wrong habit"), P("a tight schedule", "a narrow schedule"),
    P("a heavy workload", "a big workload"), P("deeply concerned", "heavily concerned"),
    P("strongly agree", "highly agree"), P("fully agree", "totally agree"),
]

FORM_T = [P(c, w) for c, w in [
    ("economic", "economy"), ("economy", "economic"), ("successful", "success"), ("success", "successful"),
    ("important", "importance"), ("importance", "important"), ("difficult", "difficulty"),
    ("difficulty", "difficult"), ("beneficial", "benefit"), ("benefit", "beneficial"),
    ("popular", "popularity"), ("popularity", "popular"), ("different", "difference"),
    ("difference", "different"), ("natural", "nature"), ("significant", "significance"),
    ("significantly", "significant"), ("rapidly", "rapid"), ("dramatically", "dramatic"),
    ("quickly", "quick"), ("carefully", "careful"), ("effectively", "effective"), ("healthy", "health"),
    ("health", "healthy"), ("development", "develop"), ("communication", "communicate"), ("ability", "able"),
    ("possible", "possibility"), ("safety", "safe"), ("responsible", "responsibility"),
    ("responsibility", "responsible"), ("danger", "dangerous"), ("dangerous", "danger"),
    ("increasingly", "increasing"), ("environmental", "environment"), ("traditional", "tradition"),
    ("tradition", "traditional"), ("cultural", "culture"), ("competition", "compete"),
    ("pollution", "pollute"), ("satisfied", "satisfy"),
]]

WRONG_T = [P(c, w) for c, w in [
    ("affect", "effect"), ("effect", "affect"), ("economic", "economical"), ("especially", "specially"),
    ("lose", "loose"), ("than", "then"), ("alone", "lonely"), ("interested", "interesting"),
    ("interesting", "interested"), ("bored", "boring"), ("excited", "exciting"), ("sensible", "sensitive"),
    ("principle", "principal"), ("historical", "historic"), ("beside", "besides"), ("quiet", "quite"),
    ("many", "much"), ("fewer", "less"), ("rob", "steal"), ("job", "work"),
]] + [
    V("bring", "", "", "take"), V("see", "", "", "watch"), V("hear", "", "", "listen"), V("say", "", "", "tell"),
    V("tell", "", "", "say"), V("learn", "", "", "teach"), V("borrow", "", "", "lend"),
    V("increase", "", "", "improve"), V("decrease", "", "", "reduce"),
]

INFORMAL_T = [P(c, w) for c, w in [
    ("children", "kids"), ("child", "kid"), ("many people", "a lot of people"), ("a large number of", "loads of"),
    ("very important", "really important"), ("obtain", "get"), ("purchase", "buy"), ("assist", "help"),
    ("approximately", "about"), ("numerous", "lots of"), ("individuals", "guys"), ("therefore", "so"),
    ("However,", "But"), ("Moreover,", "Plus,"), ("Additionally,", "Also,"), ("In addition,", "Also,"),
    ("Furthermore,", "Plus,"), ("cannot", "can't"), ("do not", "don't"), ("does not", "doesn't"),
    ("is not", "isn't"), ("are not", "aren't"), ("it is", "it's"), ("there is", "there's"),
    ("will not", "won't"), ("I am", "I'm"), ("they are", "they're"), ("going to", "gonna"),
    ("want to", "wanna"), ("people", "folks"), ("money", "cash"), ("difficult", "tough"),
    ("things", "stuff"), ("a lot", "tons"),
]]

SPELL_T = [P(c, w) for c, w in [
    ("environment", "enviroment"), ("government", "goverment"), ("receive", "recieve"),
    ("necessary", "neccessary"), ("definitely", "definately"), ("separate", "seperate"),
    ("occurred", "occured"), ("believe", "belive"), ("because", "becouse"), ("different", "diferent"),
    ("important", "importent"), ("people", "poeple"), ("successful", "sucessful"), ("develop", "develope"),
    ("knowledge", "knowlege"), ("education", "eduaction"), ("technology", "technolgy"),
    ("community", "comunity"), ("opportunity", "oportunity"), ("experience", "experiance"),
    ("interesting", "intresting"), ("beginning", "begining"), ("accommodation", "accomodation"),
    ("especially", "especialy"), ("recommend", "recomend"), ("disadvantage", "dissadvantage"),
    ("approximately", "aproximately"), ("pollution", "polution"), ("particularly", "particulary"),
    ("significant", "signifcant"), ("although", "allthough"), ("friend", "freind"), ("which", "wich"),
    ("language", "langauge"), ("country", "contry"), ("health", "helth"), ("problem", "problam"),
    ("culture", "culter"), ("benefit", "benifit"), ("example", "exemple"), ("increase", "incerase"),
    ("decrease", "decrese"), ("society", "socity"), ("popular", "populer"), ("information", "infomation"),
    ("communication", "comunication"), ("independent", "independant"), ("immediately", "immediatly"),
]]

# ---- Bo sung cho Task 1 (mo ta bieu do). Da bo cac cap luon trung moi bai: electricity->electric,
#      percentage->percent, the highest/the lowest (gay loi lap lai giong nhau o moi bai).
INFORMAL_T += [P(c, w) for c, w in [
    ("rose", "went up"), ("fell", "went down"), ("increased", "went up"), ("decreased", "went down"),
    ("declined", "went down"), ("grew", "went up"), ("significantly", "a lot"), ("substantial", "huge"),
    ("was not", "wasn't"), ("were not", "weren't"), ("did not", "didn't"), ("has not", "hasn't"),
    ("have not", "haven't"), ("very", "super"), ("reached", "hit"),
]]

COLL_T += [
    P("accounted for", "counted for"), P("accounts for", "counts for"), P("account for", "count for"),
    P("reached a peak", "arrived a peak"), P("a peak of", "a top of"), P("remained stable", "kept stable"),
    P("rose sharply", "rose strongly"), P("fell sharply", "fell strongly"),
    P("increased sharply", "increased strongly"), P("a gradual increase", "a slow increase"),
]

WRONG_T += [P(c, w) for c, w in [
    ("rose", "raised"), ("rise", "raise"), ("rises", "raises"), ("proportion", "portion"),
]]


def _compile_table(table):
    flat = [pair for g in table for pair in g]
    return [(re.compile(r"(?<![A-Za-z'])" + re.escape(c) + r"(?![A-Za-z'])", re.I), c, w) for c, w in flat]


def phrase_rule(table, extra=None):
    comp = _compile_table(table)

    def rule(text, rng):
        sites = []
        for rx, c, w in comp:
            ctx = len(w.split()) == 1 and not c.endswith(",")      # sua ra 1 tu -> keo them tu truoc vao snippet
            for m in rx.finditer(text):
                sites.append(mk(text, m.start(), m.end(), match_case(m.group(0), w), ctx=ctx))
        if extra:
            sites += extra(text, rng)
        return sites
    return rule


# ======================================================================= quy tac rieng
_PREV_AUX = {"has", "have", "had", "is", "are", "was", "were", "be", "been", "being", "am", "will", "would", "can",
             "could", "should", "may", "might", "must", "did", "does", "do", "not", "to"}
_DET = {"the", "a", "an", "this", "that", "these", "those", "its", "their", "my", "our", "his", "her", "your",
        "of", "in", "on", "by", "for", "with", "and", "or"}
_PRON_SUBJ = {"i", "we", "they", "you", "people"}
_BE_PAST = {"is": "was", "are": "were", "has": "had"}
_BE_PRES = {"was": "is", "were": "are"}

# Tu chuc nang co the ha chu hoa dau cau (khong ha ten rieng nhu Arvia, Estoria...)
_LOWERABLE = {"the", "this", "that", "it", "in", "by", "as", "a", "an", "there", "they", "these", "those", "many",
              "some", "most", "from", "at", "on", "for", "with", "while", "although", "after", "before", "over",
              "between", "among", "one", "each", "we", "people", "when", "if"}


def _dominant_tense(text):
    past = pres = 0
    for m in WORD_RE.finditer(text):
        lw = m.group(0).lower()
        if lw in ("was", "were", "had"):
            past += 1
        elif lw in ("is", "are", "has", "have", "am"):
            pres += 1
        else:
            fi = FORM_INDEX.get(lw)
            if fi and fi[1] == 2 and lw != fi[0]:
                past += 1
            elif fi and fi[1] == 1:
                pres += 1
    return "past" if past > pres else "present"


def rule_tense(text, rng):
    dom, sites = _dominant_tense(text), []
    toks = list(WORD_RE.finditer(text))
    for i, m in enumerate(toks):
        w, lw = m.group(0), m.group(0).lower()
        prev = ""
        if i and text[toks[i - 1].end():m.start()] == " ":
            prev = toks[i - 1].group(0).lower()
        new = None
        fi = FORM_INDEX.get(lw)
        if dom == "present":
            if lw in _BE_PAST:
                new = _BE_PAST[lw]
            elif lw == "have" and prev in _PRON_SUBJ:
                new = "had"
            elif fi and fi[1] == 1 and prev and prev not in _PREV_AUX and prev not in _DET:
                new = VERB_LEX[fi[0]][1]
            elif fi and fi[1] == 0 and prev in _PRON_SUBJ:
                new = VERB_LEX[fi[0]][1]
        else:
            if lw in _BE_PRES:
                new = _BE_PRES[lw]
            elif lw == "had" and prev not in _PREV_AUX:
                new = "have"
            elif fi and fi[1] == 2 and lw != fi[0] and prev not in _PREV_AUX and prev not in _DET:
                new = fi[0]
        if new:
            sites.append(mk(text, m.start(), m.end(), match_case(w, new), ctx=True))
    return sites


_BARE_NOUNS = ("education", "technology", "music", "health", "environment", "pollution", "society", "history",
               "nature", "life", "money", "television", "internet", "science", "art", "crime", "poverty",
               "unemployment", "traffic", "tourism", "exercise", "culture", "food", "water", "transport")
_PREP_BEFORE_BARE = ("of", "in", "on", "with", "for", "from", "about", "by", "to", "at", "like", "enjoy", "love",
                     "study", "learn", "improve", "affect", "use", "through", "than", "as", "and")
_BARE_RE = re.compile(r"\b(" + "|".join(_PREP_BEFORE_BARE) + r")\s+(" + "|".join(_BARE_NOUNS) + r")\b", re.I)
_ART_RE = re.compile(r"\b(the|an|a)\s+([A-Za-z]+)\b", re.I)


def rule_article(text, rng):
    sites = []
    for m in _ART_RE.finditer(text):
        art, nxt = m.group(1), m.group(2)
        cap = nxt[:1].upper() + nxt[1:] if art[0].isupper() else nxt
        sites.append(mk(text, m.start(), m.end(), cap, ctx=True))                       # bo mao tu
        if art.lower() == "a" and nxt[0].lower() not in "aeiou":                         # a + phu am -> an
            sites.append(mk(text, m.start(), m.end(), f"{match_case(art, 'an')} {nxt}"))
        elif art.lower() == "an" and nxt[0].lower() in "aeiou":                          # an + nguyen am -> a
            sites.append(mk(text, m.start(), m.end(), f"{match_case(art, 'a')} {nxt}"))
    for m in _BARE_RE.finditer(text):                                                     # them "the" thua
        sites.append(mk(text, m.start(), m.end(), f"{m.group(1)} the {m.group(2)}"))
    return sites


_COMMON_NOUNS = set("""student person child country city company problem solution reason example issue change effect
factor benefit advantage disadvantage way area year day week month hour job worker teacher parent family friend
government school university class subject idea opinion view trend number increase decrease rise fall level rate figure
percentage group member society community product service activity habit skill language culture tradition event place
building road car vehicle animal book story result""".split())
_COMMON_NOUNS |= set("""nation share source figure period proportion category pattern point step stage household
panel cost price option measure feature region sector industry resource""".split())
_QUANT_RE = re.compile(r"\b(many|several|few|various|numerous|two|three|four|five|six|seven|eight|nine|ten|these|those|"
                       r"both|different|most|other|some|multiple|countless)\s+([A-Za-z]{3,})\b", re.I)
_ONE_RE = re.compile(r"\b(a|an|one|each|every|another)\s+([A-Za-z]{3,})\b", re.I)
_UNCOUNT = {"information": "informations", "advice": "advices", "knowledge": "knowledges", "equipment": "equipments",
            "furniture": "furnitures", "research": "researches", "homework": "homeworks", "traffic": "traffics",
            "evidence": "evidences", "software": "softwares", "luggage": "luggages", "music": "musics",
            "money": "moneys", "weather": "weathers"}
_UNCOUNT_RE = re.compile(r"\b(" + "|".join(_UNCOUNT) + r")\b", re.I)
_IRREG_PL = {"children": "childs", "people": "peoples", "men": "mans", "women": "womans"}
_PL_STOP = {"this", "has", "was", "is", "does", "its", "always", "sometimes", "thus", "unless", "across", "besides",
            "whereas", "perhaps", "less", "yes", "process", "business", "class", "focus", "status", "various"}


def _singular(w):
    lw = w.lower()
    if lw.endswith("ies") and len(lw) > 4:
        return w[:-3] + "y"
    if lw.endswith(("sses", "xes", "ches", "shes", "zzes")):
        return w[:-2]
    if lw.endswith("ves"):
        return None
    if lw.endswith(("ss", "us", "is", "'s")) or not lw.endswith("s"):
        return None
    return w[:-1]


def _pluralize(w):
    if re.search(r"[^aeiou]y$", w):
        return w[:-1] + "ies"
    if re.search(r"(s|x|z|ch|sh)$", w):
        return w + "es"
    return w + "s"


def rule_plural(text, rng):
    sites = []
    for m in _QUANT_RE.finditer(text):
        q, w = m.group(1), m.group(2)
        lw = w.lower()
        if lw in _IRREG_PL:
            new = _IRREG_PL[lw]
        elif lw in _PL_STOP:
            continue
        else:
            new = _singular(w)
        if new and new.lower() != lw and len(new) >= 3:
            sites.append(mk(text, m.start(), m.end(), f"{q} {new}"))
    for m in _ONE_RE.finditer(text):
        a, w = m.group(1), m.group(2)
        if w.lower() in _COMMON_NOUNS:
            sites.append(mk(text, m.start(), m.end(), f"{a} {_pluralize(w)}"))
    for m in _UNCOUNT_RE.finditer(text):
        sites.append(mk(text, m.start(), m.end(), match_case(m.group(0), _UNCOUNT[m.group(0).lower()]), ctx=True))
    return sites + rule_plural_more(text, rng)


_NUM_RE = re.compile(r"\b(\d{1,3})\s+([a-z]{4,})\b")
_ONE_ADJ_RE = re.compile(r"\b(a|an|one|each|every|another)\s+([a-z]{3,})\s+([a-z]{3,})\b", re.I)


def rule_plural_more(text, rng):
    sites = []
    for m in _NUM_RE.finditer(text):                      # "6 countries" -> "6 country"
        n, w = m.groups()
        if n == "1" or w.lower() in _PL_STOP:
            continue
        new = _singular(w)
        if new and len(new) >= 3 and new.lower() != w.lower():
            sites.append(mk(text, m.start(), m.end(), f"{n} {new}"))
    for m in _ONE_ADJ_RE.finditer(text):                  # "a significant increase" -> "a significant increases"
        a, adj, n = m.groups()
        if n.lower() in _COMMON_NOUNS:
            sites.append(mk(text, m.start(), m.end(), f"{a} {adj} {_pluralize(n)}"))
    return sites


_SV_QTY = re.compile(r"\b(the (?:number|amount|proportion|percentage|rate|level|cost|price|figure) of (?:[A-Za-z]+ ){1,3}?)"
                     r"(is|was|has)\b", re.I)
_SV_PLUR = re.compile(r"\b(they|we|people|children|these|those|[a-z]{3,}s)\s+(are|were|have|do|don't)\b", re.I)
_SV_SING = re.compile(r"\b(it|he|she|this|that|everyone|everybody|each|someone|nobody)\s+"
                      r"(is|has|was|does|doesn't|isn't)\b", re.I)
_SING_HEADS = ("government", "technology", "education", "media", "pollution", "internet", "society", "trend", "number",
               "problem", "country", "person", "student", "city", "company", "research", "life", "world")
_SV_VERB = re.compile(r"\b(he|she|it|this|everyone|everybody|someone|nobody|(?:the |this |that |a |an |one )?(?:"
                      + "|".join(_SING_HEADS) + r"))\s+([A-Za-z]+)\b", re.I)
_SV_SWAP1 = {"is": "are", "was": "were", "has": "have"}
_SV_SWAP2 = {"are": "is", "were": "was", "have": "has", "do": "does", "don't": "doesn't"}
_SV_SWAP3 = {"is": "are", "has": "have", "was": "were", "does": "do", "doesn't": "don't", "isn't": "aren't"}


def rule_sv(text, rng):
    sites = []
    for m in _SV_QTY.finditer(text):
        v = _SV_SWAP1[m.group(2).lower()]
        sites.append(mk(text, m.start(), m.end(), m.group(1) + match_case(m.group(2), v)))
    for m in _SV_PLUR.finditer(text):
        s, v = m.group(1), m.group(2)
        sl = s.lower()
        if sl.endswith(("ss", "us", "is")) or sl in _PL_STOP:
            continue
        sites.append(mk(text, m.start(), m.end(), f"{s} {match_case(v, _SV_SWAP2[v.lower()])}"))
    for m in _SV_SING.finditer(text):
        s, v = m.group(1), m.group(2)
        sites.append(mk(text, m.start(), m.end(), f"{s} {match_case(v, _SV_SWAP3[v.lower()])}"))
    for m in _SV_VERB.finditer(text):
        s, w = m.group(1), m.group(2)
        fi = FORM_INDEX.get(w.lower())
        if fi and fi[1] == 1 and fi[0] != w.lower():
            sites.append(mk(text, m.start(), m.end(), f"{s} {match_case(w, fi[0])}"))
    return sites + rule_sv_more(text, rng)


_SV_X = {"was": "were", "is": "are", "has": "have", "does": "do", "had": "have"}
_SV_SUBJ_RE = re.compile(r"\b([A-Z][a-z]{2,}|(?:[Tt]he|[Aa]|[Tt]his|[Tt]hat|[Ee]ach|[Oo]ne) [a-z]+(?: [a-z]+)?)"
                         r"\s+(was|is|has|had|does)\b")
_SV_PLNP_RE = re.compile(r"\b((?:the|many|several|these|those|most|some|other) (?:[a-z]+ )?[a-z]+s)\s+([a-z]+)\b")
_SV_SKIP = {"there", "what", "which", "who", "how", "when", "where", "while", "that", "this", "it", "he", "she"}


def rule_sv_more(text, rng):
    sites = []
    for m in _SV_SUBJ_RE.finditer(text):                  # "Estoria was" -> "Estoria were"
        subj, v = m.group(1), m.group(2)
        last = subj.split()[-1].lower()
        if last in _SV_SKIP or (last.endswith("s") and not last.endswith("ss")):
            continue
        if re.search(r"\band\s+$", text[max(0, m.start() - 6):m.start()]):   # chu ngu ghep "X and Y were" la dung
            continue
        sites.append(mk(text, m.start(), m.end(), f"{subj} {_SV_X[v]}", prio=1 if v == "had" else 0))
    for m in _SV_PLNP_RE.finditer(text):                  # "the countries increase" -> "the countries increases"
        np_, w = m.group(1), m.group(2)
        fi = FORM_INDEX.get(w.lower())
        if fi and fi[1] == 0:
            nv = VERB_LEX[fi[0]][0]
            sites.append(mk(text, m.start(), m.end(), f"{np_} {nv}", snip=f"{np_.split()[-1]} {nv}"))
    return sites


_YEAR_RE = re.compile(r"\bin ((?:19|20)\d\d)\b")


_PREP_SWAP = {"in": ("on", "at"), "on": ("in", "at"), "at": ("in", "on"), "of": ("for", "from"),
              "for": ("of", "to"), "to": ("for", "at"), "with": ("by", "in"), "from": ("of", "by"),
              "by": ("with", "from"), "about": ("of", "for"), "into": ("to", "in")}
_TO_OBJ = {"the", "a", "an", "my", "our", "their", "his", "her", "its", "your", "this", "that", "these", "those",
           "many", "more", "all", "each", "every", "some", "most", "other", "people", "us", "them", "him", "me"}
_PREP_RE = re.compile(r"\b(" + "|".join(_PREP_SWAP) + r")\b(?= ([A-Za-z]+))", re.I)


def _prep_extra(text, rng):
    sites = [mk(text, m.start(), m.end(), f"{rng.choice(['at', 'on'])} {m.group(1)}") for m in _YEAR_RE.finditer(text)]
    for m in _PREP_RE.finditer(text):                       # du phong: doi gioi tu bat ky bang gioi tu hay nham
        w, nxt = m.group(1), m.group(2).lower()
        if w.lower() == "to" and nxt not in _TO_OBJ:
            continue                                           # "to" + dong tu = infinitive, chi doi "to" + danh tu/han dinh
        sites.append(mk(text, m.start(), m.end(), match_case(w, rng.choice(_PREP_SWAP[w.lower()])), ctx=True, prio=1))
    return sites


_ADV = "always|usually|often|never|sometimes|also|really|only"
_ADV_RE = re.compile(r"\b(I|we|they|people|students|he|she|it)\s+(" + _ADV + r")\s+([A-Za-z]+)\b")
_MODAL_RE = re.compile(r"\b(can|will|should|must|may|could|would)\s+(also|always|often|never|usually|really)\b")
_ALL_RE = re.compile(r"\b(all|both)\s+the\b", re.I)
_ENOUGH_RE = re.compile(r"\b(good|big|large|strong|old|high|easy|safe|rich|fast|smart|able|enough)\s+enough\b", re.I)
_ENOUGH2_RE = re.compile(r"\benough\s+(money|time|people|food|water|space|jobs|information)\b", re.I)
_ADJ = set("""big small important good bad new old young main major modern famous popular serious high low large huge
healthy social public global local natural economic environmental traditional negative positive""".split())
_ADJN_RE = re.compile(r"\b([A-Za-z]+)\s+([A-Za-z]+)\b")


def rule_word_order(text, rng):
    sites = []
    for m in _ADV_RE.finditer(text):
        if m.group(3).lower() in FORM_INDEX:
            sites.append(mk(text, m.start(), m.end(), f"{m.group(1)} {m.group(3)} {m.group(2)}"))
    for m in _MODAL_RE.finditer(text):
        sites.append(mk(text, m.start(), m.end(), f"{m.group(2)} {m.group(1)}"))
    for m in _ALL_RE.finditer(text):
        sites.append(mk(text, m.start(), m.end(), f"the {m.group(1).lower()}"))
    for m in _ENOUGH_RE.finditer(text):
        if m.group(1).lower() != "enough":
            sites.append(mk(text, m.start(), m.end(), f"enough {m.group(1)}"))
    for m in _ENOUGH2_RE.finditer(text):
        sites.append(mk(text, m.start(), m.end(), f"{m.group(1)} enough"))
    for m in _ADJN_RE.finditer(text):
        a, n = m.group(1), m.group(2)
        nl = n.lower()
        if a.lower() in _ADJ and (nl in _COMMON_NOUNS or (nl.endswith("s") and nl[:-1] in _COMMON_NOUNS)):
            sites.append(mk(text, m.start(), m.end(), f"{n} {a.lower()}"))
    return sites + rule_word_order_more(text, rng)


_AUX_ADV_RE = re.compile(r"\b(is|are|was|were|has|have|had|can|will|would|should)\s+"
                         r"(also|always|often|usually|never|still|just|only)\b")
# Luu y: khong dua "renewable" vao day (de nao cung co "renewable sources" -> loi lap lai o moi bai)
_ADJ2 = _ADJ | set("significant sharp steady slight dramatic overall total average "
                   "similar rapid gradual clear".split())
_ADJ_ANY_RE = re.compile(r"\b(" + "|".join(sorted(_ADJ2)) + r")\s+([a-z]{4,})\b")
_NOT_NOUN = {"than", "that", "with", "from", "were", "have", "this", "been", "also", "more", "most", "into",
             "over", "their", "there", "which", "while", "when", "about", "after", "before", "between",
             "because", "other"}


def rule_word_order_more(text, rng):
    sites = []
    for m in _AUX_ADV_RE.finditer(text):                  # "is also" -> "also is"
        sites.append(mk(text, m.start(), m.end(), f"{m.group(2)} {m.group(1)}"))
    for m in _ADJ_ANY_RE.finditer(text):                  # "significant increase" -> "increase significant"
        a, n = m.groups()
        if n in _NOT_NOUN or n in _ADJ2:
            continue
        pr = 0 if (n in _COMMON_NOUNS or n[:-1] in _COMMON_NOUNS) else 1
        sites.append(mk(text, m.start(), m.end(), f"{n} {a}", prio=pr))
    return sites


_SPLICE_RE = re.compile(r"\b([a-z]{3,})\. (The|This|It|They|There|Many|Some|These|Those|We|He|She|People|Others|"
                        r"Another|Moreover|However|Therefore|Furthermore|Additionally)\b")
_INTRO_RE = re.compile(r"\b(However|Moreover|Furthermore|Therefore|Additionally|Firstly|Secondly|Thirdly|Finally|"
                       r"Overall|Consequently|Nevertheless|Meanwhile|Similarly|Besides|In conclusion|In addition|"
                       r"For example|For instance|In contrast|On the other hand|As a result|In summary|To conclude|"
                       r"Also),\s+([A-Za-z]+)")
_CAP_RE = re.compile(r"(?<=[.!?] )([A-Z])([a-z]+)( [A-Za-z]+)?")
_LOWER_I_RE = re.compile(r"\bI (think|believe|agree|am|would|have|do|will|can|like|want)\b")


def rule_punct(text, rng):
    sites = []
    for m in _SPLICE_RE.finditer(text):                                          # comma splice
        sites.append(mk(text, m.start(), m.end(), f"{m.group(1)}, {m.group(2).lower()}"))
    for m in _INTRO_RE.finditer(text):                                           # thieu dau phay sau tu noi
        sites.append(mk(text, m.start(), m.end(), f"{m.group(0).replace(',', '', 1)}"))
    for m in _CAP_RE.finditer(text):                                             # thieu chu hoa
        sites.append(mk(text, m.start(), m.end(), f"{m.group(1).lower()}{m.group(2)}{m.group(3) or ''}"))
    for m in _LOWER_I_RE.finditer(text):
        sites.append(mk(text, m.start(), m.end(), f"i {m.group(1)}"))
    return sites


_FRAG_RE = re.compile(r"\b([a-z0-9%]+),? (because|although|while|whereas|since|which) ([^.!?\n]{10,90}[.!?])")
_FRAG2_RE = re.compile(r"\b([a-z0-9%]+), (and|but) ([a-z]+ [^.!?\n]{8,70}[.!?])")
_RUNON_RE = re.compile(r"\b([a-z0-9%]+)\. ([A-Z])([a-z]+) ([a-z]+)\b")


def rule_fragment(text, rng):
    sites = []
    for m in _FRAG_RE.finditer(text):                    # cau phu tach rieng -> fragment
        frag = f"{m.group(2).capitalize()} {m.group(3)}"
        sites.append(mk(text, m.start(), m.end(), f"{m.group(1)}. {frag}", snip=frag))
    for m in _RUNON_RE.finditer(text):                   # bo dau cham -> run-on (chi ha chu hoa tu chuc nang)
        word = (m.group(2) + m.group(3)).lower()
        if word not in _LOWERABLE:
            continue
        sites.append(mk(text, m.start(), m.end(), f"{m.group(1)} {m.group(2).lower()}{m.group(3)} {m.group(4)}"))
    for m in _FRAG2_RE.finditer(text):                   # du phong: ", and ..." thanh cau roi
        frag = f"{m.group(2).capitalize()} {m.group(3)}"
        sites.append(mk(text, m.start(), m.end(), f"{m.group(1)}. {frag}", snip=frag, prio=1))
    return sites


_INCOMPLETE_RE = re.compile(r"\b([a-z]+(?: [a-z]+)?),? (because|but|if|when|so|and|which) ([^.!?\n]{8,70})([.!?])")


def rule_incomplete(text, rng):
    sites = []
    for m in _INCOMPLETE_RE.finditer(text):
        sites.append(mk(text, m.start(), m.end(), f"{m.group(1)} {m.group(2)}{m.group(4)}"))
    return sites


_IDIOMS = [
    (re.compile(r"\b(it|that|this) (is|was) (?:very |really |so |quite )?(difficult|hard|boring|stressful|tiring|"
                r"expensive)\b", re.I), ("a piece of cake", "a walk in the park")),
    (re.compile(r"\b(it|that|this) (is|was) (?:very |really |so )?(easy|simple|cheap)\b", re.I),
     ("a hard nut to crack", "a long shot")),
    (re.compile(r"\bfeel (?:very |really |so )?(happy|great|good|excited|fine)\b", re.I), ("under the weather",)),
    (re.compile(r"\b(often|usually|every day|every weekend)\b", re.I), ("once in a blue moon",)),
]


def rule_idiom(text, rng):
    sites = []
    for rx, choices in _IDIOMS:
        for m in rx.finditer(text):
            idiom = rng.choice(choices)
            if m.re.pattern.startswith(r"\b(it|that|this)"):
                new = f"{m.group(1)} {m.group(2)} {idiom}"
            elif "feel" in m.re.pattern:
                new = f"feel {idiom}"
            else:
                new = idiom
            sites.append(mk(text, m.start(), m.end(), match_case(m.group(0), new), snip=idiom))
    return sites


_FILLERS = ["Um", "Uh", "Well", "You know", "Actually"]
_SENT_START_RE = re.compile(r"(?:^|(?<=[.!?] ))([A-Z][a-z']*)\b")
_CONJ_RE = re.compile(r"\b(and|but|because|so)\b(?=\s)")


def rule_filler(text, rng):
    sites = []
    for m in _SENT_START_RE.finditer(text):
        f = rng.choice(_FILLERS)
        sites.append(mk(text, m.start(), m.end(), f"{f}, {lower_first(m.group(1))}", snip=f"{f},"))
    for m in _CONJ_RE.finditer(text):
        f = rng.choice(["um", "uh", "you know"])
        sites.append(mk(text, m.start(), m.end(), f"{m.group(1)}, {f},", snip=f"{f},"))
    return sites


_REP_RE = re.compile(r"\b(I think|I mean|I like|I want|I have|it is|it's|they are|we can|there is|there are|"
                     r"because|and|but|so|very|the|my)\b", re.I)


def rule_repetition(text, rng):
    sites = []
    for m in _REP_RE.finditer(text):
        ph = m.group(0)
        second = lower_first(ph)
        new = f"{ph}, {second}" if " " in ph or "'" in ph else f"{ph} {second}"
        sites.append(mk(text, m.start(), m.end(), new))
    return sites


def _misspell(w, rng):
    opts = []
    for i in range(1, len(w)):
        if w[i] == w[i - 1]:
            opts.append(w[:i] + w[i + 1:])
    for i in range(2, len(w) - 2):
        if w[i] not in "aeiou" and w[i] != w[i - 1] and w[i] != w[i + 1]:
            opts.append(w[:i] + w[i] + w[i:])
        if w[i] in "aeiou" and w[i - 1] not in "aeiou" and w[i + 1] not in "aeiou":
            opts.append(w[:i] + w[i + 1:])
    for a, b in (("ie", "ei"), ("ei", "ie")):
        j = w.find(a)
        if j > 0:
            opts.append(w[:j] + b + w[j + 2:])
    opts = [o for o in opts if o != w and len(o) >= 4]
    return rng.choice(opts) if opts else None


def _spelling_extra(text, rng):
    sites = []
    for m in re.finditer(r"\b[a-z]{7,}\b", text):                                # du phong: bien dang bat ky tu dai
        bad = _misspell(m.group(0), rng)
        if bad:
            sites.append(mk(text, m.start(), m.end(), bad, prio=1))
    return sites


RULES = {
    "GRA.ARTICLE": rule_article, "GRA.TENSE": rule_tense, "GRA.PLURAL": rule_plural, "GRA.SV_AGREEMENT": rule_sv,
    "GRA.PREPOSITION": phrase_rule(PREP_T, _prep_extra), "GRA.WORD_ORDER": rule_word_order,
    "GRA.PUNCTUATION": rule_punct, "GRA.FRAGMENT_RUN_ON": rule_fragment, "GRA.INCOMPLETE_SENTENCE": rule_incomplete,
    "LEX.COLLOCATION": phrase_rule(COLL_T), "LEX.WRONG_WORD": phrase_rule(WRONG_T),
    "LEX.WORD_FORM": phrase_rule(FORM_T), "LEX.SPELLING": phrase_rule(SPELL_T, _spelling_extra),
    "LEX.INFORMAL_REGISTER": phrase_rule(INFORMAL_T), "LEX.IDIOM_MISUSE": rule_idiom,
    "FC.FILLER": rule_filler, "FC.REPETITION": rule_repetition,
}
CUE_SRC = {"GRA.PREPOSITION": PREP_T, "LEX.COLLOCATION": COLL_T, "LEX.WORD_FORM": FORM_T, "LEX.SPELLING": SPELL_T}


def rule_key(code):
    return code.split(".", 1)[1]


def supported(code):
    return rule_key(code) in RULES


def cue_phrases(plan, rng, per_code=6, total=30):
    """Cum tu 'dung' de dua vao prompt buoc A, de bai sach co san cho quy tac bam vao (collocation, gioi tu...)."""
    out = []
    for c, n in plan.get("language", {}).items():
        t = CUE_SRC.get(rule_key(c))
        if t and n > 0:
            pool = [g[0][0] for g in t if g[0][0]]
            out += rng.sample(pool, min(len(pool), n, per_code))
    rng.shuffle(out)
    return list(dict.fromkeys(out))[:total]


# Heuristic weights for QA prioritisation only; NOT IELTS scoring weights.
ERROR_SEVERITY = {
    "ARTICLE": 1, "SPELLING": 1, "TENSE": 2, "PLURAL": 2, "SV_AGREEMENT": 2,
    "PREPOSITION": 2, "COLLOCATION": 2, "WORD_FORM": 2, "WRONG_WORD": 2,
    "WORD_ORDER": 3, "FRAGMENT_RUN_ON": 3, "PUNCTUATION": 1,
}


# ======================================================================= linker co hoc (chen bang code)
_LINK_SEQ = ["Firstly", "Secondly", "Moreover"]
_TRANS_START = re.compile(r"^(?:However|Moreover|Furthermore|Firstly|Secondly|Thirdly|Finally|Overall|"
                          r"In conclusion|In addition|For example|For instance|Therefore|Similarly|Meanwhile|"
                          r"Besides|Consequently|Nevertheless|Likewise|Also|In contrast|On the other hand|"
                          r"As a result)\b", re.I)
_TRANS_ANY = re.compile(r"\b(however|moreover|therefore|similarly|meanwhile|overall|furthermore)\b", re.I)


def _soft_lower(s):
    """Chi ha chu hoa dau cau voi tu chuc nang, de khong lam hong ten rieng (Arvia, Estoria...)."""
    return lower_first(s) if s.split(" ", 1)[0].lower() in _LOWERABLE else s


def add_mechanical_linkers(text, n=3):
    parts = re.split(r"(?<=[.!?])(\s+)", text.strip())
    sents, seps = parts[0::2], parts[1::2]
    if len(sents) < 4:
        return text
    step = max(1, len(sents) // (n + 1))
    picks, i = [], step
    while len(picks) < n and i < len(sents):
        if _TRANS_START.match(sents[i]) or _TRANS_ANY.search(sents[i][:40]):
            i += 1
        else:
            picks.append(i)
            i += step
    for lk, i in zip(_LINK_SEQ, picks):
        sents[i] = f"{lk}, {_soft_lower(sents[i])}"
    out = []
    for j, s in enumerate(sents):
        out.append(s)
        if j < len(seps):
            out.append(seps[j])
    return "".join(out)


# ======================================================================= engine
def _alloc(cands, want, rng):
    chosen, by_key, got = [], collections.defaultdict(list), collections.Counter()
    for c in sorted(want, key=lambda c: len(cands.get(c, [])) / max(1, want[c])):    # ma khan site di truoc
        pool = list(cands.get(c, []))
        rng.shuffle(pool)
        pool.sort(key=lambda s: s.prio)
        for s in pool:
            if got[c] >= want[c]:
                break
            if any(_clash(s, o) for o in by_key[s.key]):
                continue
            chosen.append(s)
            by_key[s.key].append(s)
            got[c] += 1
    return chosen, got


def _apply(text, sites):
    out, pos = [], 0
    for s in sorted(sites, key=lambda s: (s.start, s.end)):
        out.append(text[pos:s.start])
        out.append(s.new)
        pos = s.end
    out.append(text[pos:])
    return "".join(out)


def inject(texts, plan, seed, tries=12):
    """texts: {key: bai sach}. Tra ve (new_texts, errors, info)."""
    rng = random.Random(seed)
    if None in texts and any(c.endswith("MECHANICAL_LINKER") for c in plan.get("flags", [])):
        texts = {**texts, None: add_mechanical_linkers(texts[None])}   # chen linker TRUOC khi chon site loi
    lang = {c: n for c, n in plan.get("language", {}).items() if n > 0}
    cands, unsupported = {}, []
    for c in lang:
        rule = RULES.get(rule_key(c))
        if rule is None:
            unsupported.append(c)
            continue
        lst = []
        for k, t in texts.items():
            for s in rule(t, rng):
                s.key, s.code = k, c
                lst.append(s)
        cands[c] = lst
    want = {c: n for c, n in lang.items() if c in cands}
    best = None
    for _ in range(max(1, tries)):
        chosen, got = _alloc(cands, want, rng)
        score = sum(got.values())
        if best is None or score > best[0]:
            best = (score, chosen, got)
        if score == sum(want.values()):
            break
    _, chosen, got = best

    new_texts, errors = {}, []
    for k, t in texts.items():
        mine = [s for s in chosen if s.key == k]
        nt = _apply(t, mine)
        new_texts[k] = nt
        for s in sorted(mine, key=lambda s: s.start):
            if s.snip and s.snip in nt:                                        # an toan: snippet phai nam trong bai
                e = {"code": s.code, "snippet": s.snip}
                errors.append({"id": k, **e} if k is not None else e)
    first = next(iter(texts))
    for c in plan.get("flags", []):                                            # loi cau truc: LLM da lam o buoc A
        e = {"code": c, "snippet": ""}
        errors.append({"id": first, **e} if first is not None else e)

    injected_counts = collections.Counter(e["code"] for e in errors if e.get("snippet"))
    severity_score = sum(ERROR_SEVERITY.get(rule_key(c).split(".")[-1], 1) * n for c, n in injected_counts.items())
    total_words = sum(len(WORD_RE.findall(txt)) for txt in new_texts.values())
    affected_words = sum(len(WORD_RE.findall(e.get("snippet", ""))) for e in errors if e.get("snippet"))
    info = {"planned": lang, "injected": dict(injected_counts),
            "unsupported": unsupported,
            "shortfall": {c: n - got[c] for c, n in want.items() if got[c] < n},
            "candidates": {c: len(v) for c, v in cands.items()},
            "severity_score": severity_score,
            "affected_words": affected_words,
            "injection_density": round(100 * sum(injected_counts.values()) / max(1, total_words), 2),
            "flags_declared_not_verified": list(plan.get("flags", []))}
    return new_texts, errors, info


# ======================================================================= demo
if __name__ == "__main__":
    demo = ("More and more people are relying on social media for their news updates rather than traditional media. "
            "The number of users has increased sharply in recent years. Many young people use the internet to get "
            "information about the government. However, false information spreads quickly, and it makes the problem "
            "more serious. People should pay attention to the quality of sources because the environment of the "
            "internet depends on the users. Education plays an important role in solving this problem.")
    plan = {"language": {"WRI.GRA.ARTICLE": 2, "WRI.GRA.TENSE": 1, "WRI.GRA.PLURAL": 2, "WRI.GRA.SV_AGREEMENT": 1,
                         "WRI.GRA.PREPOSITION": 3, "WRI.LEX.COLLOCATION": 2, "WRI.LEX.SPELLING": 2,
                         "WRI.LEX.WORD_FORM": 1, "WRI.GRA.PUNCTUATION": 1},
            "flags": ["WRI.CC.MECHANICAL_LINKER"]}
    out, errs, info = inject({None: demo}, plan, seed=1)
    print(out[None], "\n")
    for e in errs:
        print(e)
    print(info)
