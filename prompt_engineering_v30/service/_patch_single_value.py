# -*- coding: utf-8 -*-
"""Chemistry single-value = upper limit (rules-driven)."""
import io

B1 = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(B1, encoding="utf-8").read()

FN = '''def enforce_single_value_operator(plan, category):
    """Chemistry: bare single values are upper limits (rules.single_value_operator)."""
    op = category_rules(category).get("single_value_operator")
    if not op:
        return 0
    n = 0
    for t in (plan or {}).get("tables") or []:
        for b in t.get("blocks") or []:
            b.setdefault("default_operator", op)
            n += 1
    return n


def dedupe_tables(plan):'''
assert "def dedupe_tables(plan):" in s
s = s.replace("def dedupe_tables(plan):", FN, 1)
s = s.replace("""    _glob_op = "≤" if (a.category == "化学成分" and re.search(""",
              """    enforce_single_value_operator(plan, a.category)
    _glob_op = "≤" if (a.category == "化学成分" and re.search(""")
io.open(B1, "w", encoding="utf-8", newline="\n").write(s)

R = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\s5_b1_tableplan\config\rules.yaml"
r = io.open(R, encoding="utf-8").read()
old = '''  化学成分:
    take: "元素列全取（含基体/余量）"'''
new = '''  化学成分:
    take: "元素列全取（含基体/余量）"
    single_value_operator: "≤"'''
assert old in r
r = r.replace(old, new, 1)
io.open(R, "w", encoding="utf-8", newline="\n").write(r)
print("patched")
