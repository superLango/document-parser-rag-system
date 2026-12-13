#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build clean per-category item vocabulary for ALL categories.

Why: paike item_codes / primary_category are polluted across families
(布氏硬度 carries 洛氏(HRC)/维氏(HV10); 洛氏 carries 布氏(HBW)).
So we filter the global item table (1,453 items, each with `family` and `name`)
by a per-category (family, name-root regex) spec.

Output: s3_categories/category_items.json
  {cat: {items, units, aliases, cues, excludes, source}}
cues/excludes are carried over from category_cues.json (hand-written) so the
prompt behaviour stays stable; only `items`/`units` are cleaned here.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
PROFILE = os.path.join(REPO, "V2", "backend", "services", "orchestration", "data", "v2_profile")
OUT = os.path.join(ROOT, "s3_categories", "category_items.json")
CUES = os.path.join(ROOT, "s3_categories", "category_cues.json")

MAX_ITEMS = 60

# category -> (family or None, name-root regex)
SPEC = {
    "低倍": ("metallography", r"低倍|宏观"),
    "室温拉伸": ("tensile", r"^(?!.*缺口)(?!.*持久).*(Rm|ReH|ReL|屈服|抗拉|伸长率|断面收缩|拉伸)"),
    "泊松比": ("tensile", r"泊松"),
    "低温拉伸": ("tensile", r"^(?!.*缺口)(?!.*持久).*(Rm|ReH|ReL|屈服|抗拉|伸长率|断面收缩|拉伸)"),
    "高温拉伸": ("tensile", r"^(?!.*缺口)(?!.*持久).*(Rm|ReH|ReL|屈服|抗拉|伸长率|断面收缩|拉伸)"),
    "弯曲": ("bend", r"弯曲|压扁|压溃"),
    "铁素体": ("metallography", r"铁素体"),
    "非金属夹杂": ("metallography", r"夹杂"),
    "晶粒度": ("metallography", r"晶粒"),
    "高倍组织": ("metallography", r"高倍"),
    "断口": ("metallography", r"断口"),
    "金相组织": ("metallography", r"金相"),
    "硫印": ("metallography", r"硫印"),
    "塔形": ("metallography", r"塔形"),
    "显微组织": ("metallography", r"显微组织|微观组织"),
    "断裂韧性": ("fracture_toughness", r"断裂韧"),
    "布氏硬度": (None, r"布氏|HBW|HBS|HB\("),
    "洛氏硬度": (None, r"洛氏|HRC|HRA|HRB|HR15N|HR30N|HR45N"),
    "缺口持久": ("stress_rupture", r"缺口"),
    "蠕变": ("creep", r"蠕变"),
    "低周疲劳": (None, r"低周疲劳|低循环疲劳"),
    "维氏硬度": (None, r"维氏|HV"),
    "热膨胀": (None, r"热膨胀"),
    "点腐蚀": ("corrosion", r"点腐"),
    "SSC": ("corrosion", r"SSC"),
    "硫化氢应力开裂": ("corrosion", r"硫化氢|SSC"),
    "磁性能": (None, r"磁性能"),
    "残余应力": (None, r"残余应力"),
    "硬化层": ("metallography", r"硬化层"),
    "碳化物和Ni3Nb相": ("metallography", r"碳化物和Ni3Nb"),
    "脱碳层": ("metallography", r"脱碳"),
    "艾氏冲击": ("impact", r"艾氏"),
    "点蚀当量": ("corrosion", r"点蚀"),
    "扫描电镜": (None, r"扫描电镜"),
    "紧固件": (None, r"紧固件"),
    "抗氧化": (None, r"抗氧化"),
    "α层": ("metallography", r"α层"),
    "碳化物": ("metallography", r"碳化物"),
    "表面污染层": ("metallography", r"表面污染"),
    "SCC": ("corrosion", r"SCC"),
    "抗氢致开裂": ("corrosion", r"氢致"),
    "晶粒度分布": ("metallography", r"晶粒"),
    "渗碳层": ("metallography", r"渗碳"),
    "电导率": (None, r"电导率"),
    "渗氮层": ("metallography", r"渗氮"),
    "最小破断拉力": (None, r"破断"),
    "α相": ("metallography", r"α相"),
    "表面腐蚀": ("corrosion", r"表面腐"),
    "带状组织": ("metallography", r"带状"),
    "微观组织": ("metallography", r"微观组织"),
    "探伤": (None, r"探伤|超声波|超声检测|射线|磁粉|渗透|涡流|(?-i:(?<![A-Za-z])UT(?![A-Za-z]))|(?-i:(?<![A-Za-z])MT(?![A-Za-z]))|(?-i:(?<![A-Za-z])PT(?![A-Za-z]))|(?-i:(?<![A-Za-z])RT(?![A-Za-z]))"),
    "伪渗碳": ("metallography", r"伪渗碳"),
    "裂纹扩展速率": ("fracture_toughness", r"裂纹扩展"),
    "化学成分": ("chemical_composition", r"."),
    "相变点": (None, r"相变"),
    "应力腐蚀": ("corrosion", r"应力腐"),
    "热稳定": (None, r"热稳定"),
    "晶间腐蚀": ("corrosion", r"晶间"),
    "室温缺口拉伸": ("tensile", r"^(?!.*无缺口)(?!.*冲击)(?!.*持久).*缺口"),
    "低温冲击": ("impact", r"."),
    "夏比冲击": ("impact", r"."),
    "组合持久": ("stress_rupture", r"."),
    "高温光滑持久": ("stress_rupture", r"."),
    "高温缺口拉伸": ("tensile", r"^(?!.*无缺口)(?!.*冲击)(?!.*持久).*缺口"),
    "高周疲劳": (None, r"疲劳"),
    "淬透性": (None, r"淬透"),
    "步冷实验": (None, r"步冷"),
    "耐盐雾腐蚀": ("corrosion", r"盐雾"),
    "剪切强度": ("bend", r"剪"),
    "落锤": (None, r"落锤"),
    "缺口低周疲劳": (None, r"疲劳"),
    "纯结度": ("metallography", r"纯净|纯洁|纯结"),
    "循环持久": ("stress_rupture", r"持久"),
    "电镜能谱": (None, r"能谱"),
    "旋转弯曲疲劳": (None, r"疲劳"),
    "气体分析": ("chemical_composition", r"^O$|^N$|^H$|氧|氮|氢"),
    "压缩试验": ("bend", r"压缩|压"),
    "热处理制度": (None, r"热处理"),
}


def main():
    v = json.load(open(os.path.join(PROFILE, "paike_vocab.json"), encoding="utf-8"))
    cats = v["categories"]
    items = list(v["items"].values())
    cues = json.load(open(CUES, encoding="utf-8"))

    names = list(cats) + ["热处理制度"]
    out, empty = {}, []
    for cat in names:
        c = cats.get(cat) or {}
        family, roots = SPEC.get(cat, (None, re.escape(cat)))
        pat = re.compile(roots, re.I)
        fam_hit = [it for it in items if (family is None or it.get("family") == family)
                   and pat.search(it.get("name") or "")]
        glob_hit = [it for it in items if pat.search(it.get("name") or "")]
        # family is the primary filter; fall back to global name match when the
        # family pool is too small (e.g. some 洛氏 items sit in family "?")
        hit = fam_hit if len(fam_hit) >= 3 else glob_hit
        if not hit and family:
            hit = [it for it in items if it.get("family") == family]
        picked = sorted({it["name"] for it in hit})[:MAX_ITEMS]
        units = sorted({it.get("unit") for it in hit if it.get("unit")})
        if not picked:
            empty.append(cat)
        cc = cues.get(cat) or {}
        out[cat] = {
            "items": picked,
            "units": units,
            "aliases": [cat] + list(c.get("aliases") or []),
            "cues": cc.get("cues") or [],
            "excludes": cc.get("excludes") or [],
            "source": "family+name-root" if picked else "empty",
        }

    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote", OUT, "categories", len(out))
    print("total items assigned", sum(len(x["items"]) for x in out.values()))
    print("empty categories:", empty)


if __name__ == "__main__":
    main()
