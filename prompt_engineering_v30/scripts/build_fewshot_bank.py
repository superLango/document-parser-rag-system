#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build per-type few-shot bank from audited plan outputs (grid + plan)."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "eval", "reports", "data30_run")
BANK = os.path.join(ROOT, "s5_b1_tableplan", "examples_bank")
os.makedirs(BANK, exist_ok=True)

# (n, type, quality)  quality: good|partial — only good used as few-shot
PICKS = {
    "P1_grade_wide": [(10, "good")],
    "P2_item_rows": [(5, "good")],
    "P3_record": [(17, "good")],
    "P5_multi_block": [(0, "good")],
    "P7_key_value": [],
}


def main():
    res = {r["n"]: r for r in json.load(open(os.path.join(RUN, "results.json"), encoding="utf-8"))}
    for typ, picks in PICKS.items():
        rows = []
        for n, q in picks:
            r = res.get(n)
            if not r or not r.get("parsed"):
                continue
            plan = json.load(open(r["plan_file"], encoding="utf-8"))["plan"]
            rows.append({"type": typ, "quality": q, "table_id": "TBL",
                         "category": r["category"], "caption": r["caption"],
                         "grid_text": r["grid"], "plan": plan})
        p = os.path.join(BANK, typ + ".jsonl")
        with open(p, "w", encoding="utf-8") as f:
            for x in rows:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
        print(typ, len(rows))


if __name__ == "__main__":
    main()
