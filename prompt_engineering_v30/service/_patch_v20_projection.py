# -*- coding: utf-8 -*-
"""Patch v20 orchestration: pass through dedicated fields + heat conditions."""
import io

BASE = "/home/lango/projects/extract_doc_v20/app/services/orchestration/pipeline_v2"
PROJ = BASE + "/projection.py"
RUNNER = BASE + "/runner.py"

proj_old = '''def normalize_record(record: dict[str, Any]) -> dict[str, str]:
    row = {col: "" for col in DISPLAY_COLUMNS}
    for src, dst in _FIELD_MAP.items():
        value = record.get(src)
        if value in (None, ""):
            continue
        row[dst] = str(value).strip()
    return row'''
proj_new = '''def normalize_record(record: dict[str, Any]) -> dict[str, str]:
    row = {col: "" for col in DISPLAY_COLUMNS}
    for src, dst in _FIELD_MAP.items():
        value = record.get(src)
        if value in (None, ""):
            continue
        row[dst] = str(value).strip()
    # pass through dedicated fields (e.g. heat-treatment 12 fields)
    for key, value in record.items():
        if key in row or key in _FIELD_MAP:
            continue
        if value in (None, ""):
            continue
        row[key] = str(value).strip()
    return row'''

runner_old = '''                    "grade": rec.get("材料牌号") or rec.get("grade") or "",
                    "conditions": {}, "properties": rec,'''
runner_new = '''                    "grade": rec.get("材料牌号") or rec.get("grade") or "",
                    "conditions": {k: rec.get(k) for k in ("工序名称", "工艺名称", "项目大类") if rec.get(k)},
                    "properties": rec,'''

s = io.open(PROJ, encoding="utf-8").read()
assert proj_old in s, "projection block not found"
io.open(PROJ, "w", encoding="utf-8", newline="\n").write(s.replace(proj_old, proj_new))

s = io.open(RUNNER, encoding="utf-8").read()
assert runner_old in s, "runner block not found"
io.open(RUNNER, "w", encoding="utf-8", newline="\n").write(s.replace(runner_old, runner_new))
print("patched")
