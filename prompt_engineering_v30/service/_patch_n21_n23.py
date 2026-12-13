# -*- coding: utf-8 -*-
"""N21/N23: pointer text skip + numeric-only operator."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"
s = io.open(P, encoding="utf-8").read()

HELPER = '''PTR_RE = re.compile(r"^(按|见|应符合|参照|依据).{0,24}(章|条|规定|执行)|不要求(试验|检验)")


def is_pointer_text(v):
    return bool(PTR_RE.search(str(v or "")))


def cell(rows, r, c):'''
assert "def cell(rows, r, c):" in s
s = s.replace("def cell(rows, r, c):", HELPER, 1)

# N23 numeric-only operator (items branch)
old = '''                op = op.replace(">=", "≥").replace("<=", "≤")
                if op and not any(s in val for s in ("≤", "≥", "<", ">", "~", "～")):
                    val = op + val'''
new = '''                op = op.replace(">=", "≥").replace("<=", "≤")
                if op and re.match(r"^[<>≤≥±]?\\s*\\d", val) and not any(
                        s in val for s in ("≤", "≥", "<", ">", "~", "～")):
                    val = op + val'''
assert old in s
s = s.replace(old, new, 1)

# N21 pointer skip: items branch
old = '''                rec = dict(base)
                if it.get("name"):'''
new = '''                if is_pointer_text(val):
                    continue
                rec = dict(base)
                if it.get("name"):'''
assert old in s
s = s.replace(old, new, 1)

# N21: matrix branch
old = '''                    rec = {"项目名称": name, "标准要求": val}'''
new = '''                    if is_pointer_text(val):
                        continue
                    rec = {"项目名称": name, "标准要求": val}'''
assert old in s
s = s.replace(old, new, 1)

# N21: text/record-column branch
old = '''                    rec = {"项目名称": (cols_meta.get(col) or {}).get("name") or "",
                           "标准要求": val,'''
new = '''                    if is_pointer_text(val):
                        continue
                    rec = {"项目名称": (cols_meta.get(col) or {}).get("name") or "",
                           "标准要求": val,'''
assert old in s
s = s.replace(old, new, 1)

io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
