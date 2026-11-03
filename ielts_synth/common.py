"""Tien ich dung chung: doc spec/taxonomy, RNG xac dinh theo seed, kiem tra van ban."""
import hashlib
import json
import random
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
CODE_RE = re.compile(r"^[A-Z]{3}\.[A-Z_]+\.[A-Z_]+$")
VER_RE = re.compile(r"^v\d+(\.\d+){0,2}$")
VIET_RE = re.compile(
    "[àáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ]", re.I)
MARKDOWN_RE = re.compile(r"(\*\*|__|^#{1,6}\s|^\s*[-*•]\s|```)", re.M)
STAGE_DIR_RE = re.compile(r"(\[[^\]]*\]|\([^)]*\))")
META_RE = re.compile(r"\b(band|ielts|as an ai|language model|simulat\w*|error plan)\b", re.I)


def p(path):
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


def load_spec(path="spec.yaml"):
    return yaml.safe_load(p(path).read_text(encoding="utf-8"))


def read_json(path):
    return json.loads(p(path).read_text(encoding="utf-8"))


def write_json(path, obj):
    path = p(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def read_jsonl(path):
    path = p(path)
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_jsonl(path, rows):
    path = p(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def rng_for(seed, *keys):
    """RNG xac dinh: cung (seed, keys) -> cung ket qua, bat ke thu tu chay (P9 tai lap)."""
    h = hashlib.sha256(("|".join(map(str, (seed,) + keys))).encode()).hexdigest()
    return random.Random(int(h[:16], 16))


def round_half(x):
    return round(x * 2) / 2


def clip(x, lo, hi):
    return max(lo, min(hi, x))


def count_words(s):
    return len(s.split())


def tier(band):
    return "low" if band <= 5.0 else ("mid" if band <= 6.5 else "high")


def profile(profiles, band):
    for pr in profiles:
        if abs(pr["band"] - band) < 1e-9:
            return pr
    raise KeyError(f"no band profile for {band}")


def code_for(spec, prefix, key):
    """'GRA.ARTICLE' + 'SPE' -> 'SPE.GRA.ARTICLE' (co alias cho Speaking)."""
    if prefix == "SPE":
        key = spec["speaking"].get("alias", {}).get(key, key)
    return f"{prefix}.{key}"


def load_taxonomy(path):
    """Kiem tra dung schema Taxonomy/TaxonomyError cua nhom; tra ve dict code -> entry."""
    tax = read_json(path)
    assert VER_RE.match(tax["version"]), f"bad version {tax['version']}"
    assert len(tax["errors"]) >= 1
    out = {}
    for e in tax["errors"]:
        assert CODE_RE.match(e["code"]), f"bad code {e['code']}"
        assert e["label"] and e["description"], e["code"]
        assert e["code"] not in out, f"duplicate code {e['code']}"
        out[e["code"]] = e
    return out


def load_hints(path, taxonomy):
    hints = read_json(path)
    missing = [c for c in hints if c not in taxonomy]
    assert not missing, f"hints for unknown codes: {missing}"
    return hints


def render(template, **kw):
    """Thay {{ten_bien}}; bao loi neu thieu bien."""
    def sub(m):
        k = m.group(1)
        if k not in kw:
            raise KeyError(f"missing template variable {k}")
        return str(kw[k])
    return re.sub(r"\{\{(\w+)\}\}", sub, template)
