# -*- coding: utf-8 -*-
"""One-off repair: reverse GBK mojibake and restore the 16 damaged S6 lines."""
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s6_min.py"

FIX = {
    37: '    core = re.split(r"[（(]", name)[0].strip()',
    39: '    m = re.search(r"[（(]([^）)]+)[）)]", name)',
    45: '    PREF = {"抗拉强度": "Rm", "屈服强度": "Rp0.02", "断后伸长率": "A", "断面收缩率": "Z"}',
    47: '                 if re.split(r"[（(]", v)[0].strip() == core or v.startswith(core)]',
    56: '                if "(%s)" % sym in v or "（%s）" % sym in v:',
    59: '            if re.search(r"[（(][^）)]+[）)]", v):',
    64: '            if "(%s)" % sym in v or "（%s）" % sym in v:',
    87: '        if b == "" and any(k in a for k in ("不大于", "不小于", "不超过", "不低于", "≤", "≥", ">=", "<=")):',
    90: '    for a, b in (("\\\\leqslant", "≤"), ("\\\\geqslant", "≥"), ("\\\\leq", "≤"), ("\\\\geq", "≥")):',
    92: '    for a, b in (("不大于", "≤"), ("不小于", "≥"), ("不超过", "≤"), ("不低于", "≥"),',
    93: '                 ("小于等于", "≤"), ("大于等于", "≥"), (">=", "≥"), ("<=", "≤")):',
    136: '                if not val or val in ("-", "—", "/", "--", "——", "－"):',
    154: '                    if not val or val in ("-", "—", "/", "--", "——", "－"):',
    191: '                if not val or val in ("-", "—", "/", "--", "——", "－"):',
    194: '                op = op.replace(">=", "≥").replace("<=", "≤")',
    195: '                if op and not any(s in val for s in ("≤", "≥", "<", ">", "~", "～")):',
}

b = open(P, "rb").read()
if b.startswith(b"\xef\xbb\xbf"):
    b = b[3:]
s = b.decode("utf-8", errors="replace")
t = s.encode("gb18030").decode("utf-8", errors="replace")
lines = t.splitlines()
for no, text in FIX.items():
    lines[no - 1] = text
out = "\n".join(lines) + "\n"
io.open(P, "w", encoding="utf-8", newline="\n").write(out)
print("written", len(out))
