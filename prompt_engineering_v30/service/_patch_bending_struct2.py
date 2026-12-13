# -*- coding: utf-8 -*-
import io

P = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30\scripts\run_s5_b1_one.py"
s = io.open(P, encoding="utf-8").read()

old = '''        hp = meta.get("header_paths") or []
        grid = parse_grid(meta.get("grid_text") or "")
        if not grid:
            continue
        ncols = max([c for (_, c) in grid] or [0]) + 1
        grade_col = next((i for i in range(ncols)
                          if any(k in "/".join(str(x) for x in (hp[i] if i < len(hp) else []))
                                 for k in ("牌号", "钢号", "型号"))), None)
        if grade_col is None:
            grade_col = 0
        best = None
        for c in range(ncols):
            leaf = "/".join(str(x) for x in (hp[c] if c < len(hp) else []))
            if "°" not in leaf:
                continue'''
new = '''        paths = {int(c.get("col", -1)): str(c.get("header_path") or "")
                 for c in (meta.get("columns_meta") or [])}
        grid = parse_grid(meta.get("grid_text") or "")
        if not grid or not paths:
            continue
        grade_col = next((i for i, p in paths.items()
                          if any(k in p for k in ("牌号", "钢号", "型号"))), 0)
        best = None
        for c, leaf in paths.items():
            if "°" not in leaf:
                continue'''
assert old in s
s = s.replace(old, new, 1)

old2 = '''            b["item_groups"] = [{"name": str((hp[best] or [""])[-1] if best < len(hp) else "弯曲"),
                                 "cols": [int(best)]}]'''
new2 = '''            b["item_groups"] = [{"name": str(paths.get(best, "弯曲").split("/")[-1]),
                                 "cols": [int(best)]}]'''
assert old2 in s
s = s.replace(old2, new2, 1)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
