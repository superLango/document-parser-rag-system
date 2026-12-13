#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Append a clause+method few-shot (hardness -> GB/T 231.1) to B2 examples."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
EX = os.path.join(ROOT, "s5_b2_supplement", "examples.jsonl")
IDX = os.path.join(REPO, "V2", "data", "b1_183_index", "0Cr13Ni8Mo2Al技术条件", "structure_chunks.json")

doc = json.load(open(IDX, encoding="utf-8"))
ch = {c["chunk_id"]: c for c in doc["chunks"]}
sec13, sec55 = ch["SEC_00013"]["text"], ch["SEC_00055"]["text"]
common = {"schema_version": "s4.common.v1", "doc_id": "0Cr13Ni8Mo2Al技术条件",
          "grades": {"mode": "single", "items": [{"grade": "0Cr13Ni8Mo2Al", "refs": []}]},
          "common_evidence": []}

ex = {"id": "0Cr13:条款+方法",
      "input": {"category": "布氏硬度", "document_meta": {"doc_id": "0Cr13Ni8Mo2Al技术条件"},
                "clauses": [{"chunk_id": "SEC_00013", "title": "3.3 硬度", "text": sec13}],
                "requests": [],
                "method_clauses": [{"chunk_id": "SEC_00055", "title": "4.4.2 布氏硬度", "text": sec55}],
                "support_tables": [], "common": common, "item_vocab": []},
      "expected": {
          "clause_records": [{
              "record_id": "CL_SEC_00013_1", "chunk_id": "SEC_00013",
              "材料牌号": "0Cr13Ni8Mo2Al", "项目名称": "布氏硬度",
              "标准要求": "≤363", "单位": "HB", "试验方法": "GB/T 231.1",
              "试验温度": "", "取样数量": "", "取样位置": "", "取样方向": "",
              "取样说明": "", "尺寸厚度": "", "试样状态": "",
              "quote": "1/2 半径或 1/4 厚度处的硬度应不大于 363HB 或等效硬度值",
              "record_type": "requirement", "confidence": "high"}],
          "supplements": [], "gaps": []}}

rows = [json.loads(l) for l in open(EX, encoding="utf-8") if l.strip()]
rows = [r for r in rows if r.get("id") != ex["id"]]
rows.append(ex)
with open(EX, "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("examples", len(rows), [r["id"] for r in rows])
