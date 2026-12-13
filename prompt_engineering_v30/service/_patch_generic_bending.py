# -*- coding: utf-8 -*-
"""Disable forced bending rewrite; gap when category columns unrecognized."""
import io
import json

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

# remove forced calls
s = s.replace("    enforce_bending(plan, tables, a.category)\n", "")
s = s.replace("        enforce_bending(plan, tables, a.category)\n", "")
# keep hint out of payload to avoid biasing classification? keep harmless; remove call only.

# gaps for dropped tables
old = '''    if dropped_tables:
        plan["tables"] = [t for t in (plan or {}).get("tables") or []
                          if t.get("table_id") not in set(dropped_tables)]
        n += len(dropped_tables)'''
new = '''    if dropped_tables:
        plan["tables"] = [t for t in (plan or {}).get("tables") or []
                          if t.get("table_id") not in set(dropped_tables)]
        for _tid in dropped_tables:
            plan.setdefault("gaps", []).append(
                {"table_id": _tid,
                 "reason": "未识别到%s列（候选词：%s）" % (category, "/".join(req))})
        n += len(dropped_tables)'''
assert old in s
s = s.replace(old, new, 1)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)

# append two few-shot examples (bending / low-temp impact wording variants)
E = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\s5_b1_tableplan\examples.jsonl"
ex = [
    {"id": "ex_bending_d2a", "format": "wide",
     "input": {"category": "弯曲", "document_meta": {"doc_id": "ex", "title": "", "standard_no": ""},
               "item_vocab": [{"name": "弯曲试验", "aliases": ["冷弯"], "unit": ""}],
               "s4_evidence": ["TBL_EXB"],
               "tables": [{"table_id": "TBL_EXB", "caption": "表 弯曲试验",
                           "section_path": "", "clause_titles": [],
                           "grid_text": "TABLE TBL_EXB | 表 弯曲试验\n[R0|C0]牌号 [R0|C1]弯曲角度 [R0|C2]弯心直径\n[R1|C0]06Cr19Ni10 [R1|C1]180° [R1|C2]D=2a"}]},
     "expected": {"contract_version": "b1_extended_tableplan_v1", "category": "弯曲",
                  "tables": [{"table_id": "TBL_EXB", "orientation": "wide",
                              "blocks": [{"row_axis": {"role": "grade", "col": 0, "field": "材料牌号"},
                                          "item_groups": [{"name": "180°", "cols": [2]}],
                                          "record_columns": [2], "condition_columns": [],
                                          "column_attrs": []}]}],
                  "gaps": []}},
    {"id": "ex_impact_low_temp", "format": "matrix",
     "input": {"category": "低温冲击", "document_meta": {"doc_id": "ex", "title": "", "standard_no": ""},
               "item_vocab": [{"name": "冲击吸收能量(KU2)", "aliases": ["冲击韧性", "Akv"], "unit": "J"}],
               "s4_evidence": ["TBL_EXI"],
               "tables": [{"table_id": "TBL_EXI", "caption": "表 冲击试验",
                           "section_path": "", "clause_titles": [],
                           "grid_text": "TABLE TBL_EXI | 表 冲击试验\n[R0|C0]牌号 [R0|C1]试验温度 [R0|C2]冲击韧性 Akv/J\n[R1|C0]06Cr19Ni10 [R1|C1]-40 [R1|C2]≥27"}]},
     "expected": {"contract_version": "b1_extended_tableplan_v1", "category": "低温冲击",
                  "tables": [{"table_id": "TBL_EXI", "orientation": "matrix",
                              "blocks": [{"row_axis": {"role": "grade", "col": 0, "field": "材料牌号"},
                                          "condition_columns": [{"col": 1, "name": "试验温度"}],
                                          "item_groups": [{"name": "冲击吸收韧性(Akv)", "cols": [2]}],
                                          "record_columns": [2], "column_attrs": []}]}],
                  "gaps": []}},
]
with io.open(E, "a", encoding="utf-8", newline="\n") as f:
    for e in ex:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")
print("patched")
