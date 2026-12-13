# -*- coding: utf-8 -*-
"""Profile-aware vocabulary loading (paike default, ht optional)."""
import io

S3 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s3_one.py"
s = io.open(S3, encoding="utf-8").read()
old = '''def load_vocab(path):
    v = json.load(open(path, encoding="utf-8"))["categories"]
    over = json.load(open(os.path.join(ROOT, "s3_categories", "vocab_overrides.json"),
                          encoding="utf-8")).get("add", {})
    cues = json.load(open(os.path.join(ROOT, "s3_categories", "category_cues.json"),
                          encoding="utf-8"))
    items = json.load(open(os.path.join(ROOT, "s3_categories", "category_items.json"),
                           encoding="utf-8"))'''
new = '''def load_vocab(path):
    profile = (os.environ.get("V30_VOCAB_PROFILE") or "paike").strip()
    base_dir = os.path.join(ROOT, "s3_categories")
    if profile and profile != "paike":
        base_dir = os.path.join(base_dir, profile)
        pv = os.path.join(base_dir, "paike_vocab.json")
        if os.path.exists(pv):
            path = pv
    v = json.load(open(path, encoding="utf-8"))["categories"]
    over = json.load(open(os.path.join(base_dir, "vocab_overrides.json"),
                          encoding="utf-8")).get("add", {}) if os.path.exists(
        os.path.join(base_dir, "vocab_overrides.json")) else {}
    cues = json.load(open(os.path.join(base_dir, "category_cues.json"),
                          encoding="utf-8"))
    items = json.load(open(os.path.join(base_dir, "category_items.json"),
                           encoding="utf-8"))'''
assert old in s
s = s.replace(old, new, 1)
io.open(S3, "w", encoding="utf-8", newline="\n").write(s)

V = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\vocab_service.py"
v = io.open(V, encoding="utf-8").read()
old = '''ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
_BASE_CANDIDATES = [
    os.environ.get("V30_VOCAB_PATH") or "",
    os.path.join(ROOT, "s3_categories", "paike_vocab.json"),
    os.path.join(REPO, "V2/backend/services/orchestration/data/v2_profile/paike_vocab.json"),
]
BASE = next((p for p in _BASE_CANDIDATES if p and os.path.exists(p)), _BASE_CANDIDATES[0])'''
new = '''ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
_PROFILE = (os.environ.get("V30_VOCAB_PROFILE") or "paike").strip()
_PROFILE_DIR = os.path.join(ROOT, "s3_categories", _PROFILE) if _PROFILE and _PROFILE != "paike" else ""
_BASE_CANDIDATES = [
    os.environ.get("V30_VOCAB_PATH") or "",
    os.path.join(_PROFILE_DIR, "paike_vocab.json") if _PROFILE_DIR else "",
    os.path.join(ROOT, "s3_categories", "paike_vocab.json"),
    os.path.join(REPO, "V2/backend/services/orchestration/data/v2_profile/paike_vocab.json"),
]
BASE = next((p for p in _BASE_CANDIDATES if p and os.path.exists(p)), _BASE_CANDIDATES[0])'''
assert old in v
v = v.replace(old, new, 1)
v = v.replace('ITEMS_JSON = os.path.join(ROOT, "s3_categories", "category_items.json")',
              'ITEMS_JSON = os.path.join(_PROFILE_DIR or os.path.join(ROOT, "s3_categories"), "category_items.json")')
io.open(V, "w", encoding="utf-8", newline="\n").write(v)
print("patched")
