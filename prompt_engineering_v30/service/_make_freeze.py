# -*- coding: utf-8 -*-
"""Generate freeze manifest for prompt_engineering_v30 delivery."""
import hashlib
import json
import os

ROOT = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30"
DIRS = ["scripts", "s2_index", "s3_categories", "s4_evidence", "s5_b1_tableplan",
        "s5_b2_supplement", "_shared", "validators", "service"]
FILES = ["CONVENTIONS.md", "HANDOFF.md", "MODEL_SERVING.md", "PROMPT_MAINTENANCE.md",
         "README.md", "registry.yaml", "S3_SUMMARY.md", "S4_SUMMARY.md",
         "S5B1_SUMMARY.md", "S5B2_SUMMARY.md", "S6_SUMMARY.md",
         "DELIVERY_v30_FROZEN_20261213.md"]
EXCLUDE_DIRS = {"__pycache__", "corpus10", "corpus100", "tasks", "artifacts", "logs"}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


items = []
for name in FILES:
    p = os.path.join(ROOT, name)
    if os.path.exists(p):
        items.append({"path": name, "size": os.path.getsize(p), "sha256": sha(p)})
for d in DIRS:
    base = os.path.join(ROOT, d)
    for cur, dirs, files in os.walk(base):
        dirs[:] = [x for x in dirs if x not in EXCLUDE_DIRS]
        for f in files:
            if f.endswith((".pyc", ".log")) or f.startswith("."):
                continue
            p = os.path.join(cur, f)
            rel = os.path.relpath(p, ROOT).replace("\\", "/")
            items.append({"path": rel, "size": os.path.getsize(p), "sha256": sha(p)})
items.sort(key=lambda x: x["path"])
out = {"release": "v30-frozen-20261213", "generated_at": "2026-12-13T19:45:00+08:00",
       "root": "prompt_engineering_v30", "file_count": len(items), "files": items}
os.makedirs(os.path.join(ROOT, "release"), exist_ok=True)
dst = os.path.join(ROOT, "release", "freeze_manifest_20261213.json")
with open(dst, "w", encoding="utf-8", newline="\n") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print("manifest", dst, len(items))
