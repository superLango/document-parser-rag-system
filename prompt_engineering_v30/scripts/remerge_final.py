#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Re-merge final_records.json from existing s6/b2 outputs (no model calls)."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "corpus100", "out")
HEAT = "热处理制度"
HEAT_FIELDS = ["材料牌号", "工序名称", "工艺名称", "项目大类", "保温温度", "保温时间",
               "升温速率", "降温速率", "装炉温度", "出炉温度", "冷却介质", "介质温度"]


def merge_doc(d):
    records = []
    for cat in sorted(os.listdir(d)):
        cd = os.path.join(d, cat)
        if not os.path.isdir(cd):
            continue
        s6p = os.path.join(cd, "s6.json")
        b2p = os.path.join(cd, "b2.json")
        if not os.path.exists(s6p):
            continue
        recs = json.load(open(s6p, encoding="utf-8")).get("records") or []
        sup, clauses, heat = [], [], []
        if os.path.exists(b2p):
            pr = json.load(open(b2p, encoding="utf-8")).get("pred") or {}
            sup = pr.get("supplements") or []
            clauses = pr.get("clause_records") or []
            heat = pr.get("heat_records") or []
        for r in recs:
            rr = {k: v for k, v in r.items() if not k.startswith("_")}
            for s in sup:
                for k, v in (s.get("fields") or {}).items():
                    if v and not rr.get(k):
                        rr[k] = v
            rr["类别"] = cat
            for k in ("材料牌号", "项目名称", "标准要求", "单位", "试验方法", "试验温度",
                      "取样数量", "取样位置", "取样方向", "取样说明", "试样状态",
                      "尺寸厚度", "锻件类型"):
                rr.setdefault(k, "")
            records.append(rr)
        for c in clauses:
            rr = {"类别": cat}
            for k in ("材料牌号", "项目名称", "标准要求", "单位", "试验方法", "试验温度",
                      "取样数量", "取样位置", "取样方向", "取样说明", "试样状态",
                      "尺寸厚度", "锻件类型"):
                rr[k] = c.get(k) or ""
            records.append(rr)
        if cat == HEAT:
            for h in heat:
                row = {k: str(h.get(k) or "") for k in HEAT_FIELDS}
                row["项目名称"] = row.get("工序名称", "")
                row["标准要求"] = " ".join(x for x in [row.get("保温温度"), row.get("保温时间"),
                                                      row.get("冷却介质")] if x)
                row["单位"] = "°C"
                row["试验温度"] = row.get("保温温度", "")
                row["类别"] = cat
                records.append(row)
    return records


def main():
    n = 0
    for slug in sorted(os.listdir(OUT)):
        d = os.path.join(OUT, slug)
        if not os.path.isdir(d):
            continue
        recs = merge_doc(d)
        json.dump(recs, open(os.path.join(d, "final_records.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        n += 1
    print(json.dumps({"documents": n}))


if __name__ == "__main__":
    main()
