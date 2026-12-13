# -*- coding: utf-8 -*-
"""Build cleaned HT vocabulary (paike-style) from the HT item/method mapping xlsx."""
from __future__ import annotations

import collections
import json
import os
import re

import openpyxl

XLSX = r"D:\software\xwechat_files\wxid_4a36u9h04ol222_a960\msg\file\2026-12\HT项目大类，检测项目，方法对照表.xlsx"
ROOT = r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30"
OUT = os.path.join(ROOT, "s3_categories", "ht")

# feature -> canonical category (None = drop)
FEATURE_MAP = {
    "化学成分": "化学成分",
    "气体分析": "气体分析",
    "室温拉伸": "室温拉伸",
    "高温拉伸": "高温拉伸",
    "低温拉伸": "低温拉伸",
    "真空高温拉伸试验": "高温拉伸",
    "持久试验": "高温光滑持久",
    "真空持久试验": "高温光滑持久",
    "蠕变试验": "蠕变",
    "真空蠕变试验": "蠕变",
    "冲击试验": "夏比冲击",
    "硬度试验": "布氏硬度",
    "弯曲试验": "弯曲",
    "压扁试验": "压扁试验",
    "扩口试验": "扩口试验",
    "低倍": "低倍",
    "高倍": "高倍组织",
    "晶间腐蚀": "晶间腐蚀",
    "均匀腐蚀": "均匀腐蚀",
    "热稳定": "热稳定",
    "压缩试验": "压缩试验",
    "真空压缩试验": "压缩试验",
    "剪切试验": "剪切强度",
    "真空剪切试验": "剪切强度",
    "高周疲劳试验": "高周疲劳",
    "低周疲劳试验": "低周疲劳",
    "相变点": "相变点",
    "线膨胀系数": "热膨胀",
    "泊松比": "泊松比",
    "动态泊松比": "泊松比",
    "弹性模量": "弹性模量",
    "动态弹性模量": "弹性模量",
    "平面应变断裂韧度": "断裂韧性",
    "裂纹扩展速率": "裂纹扩展速率",
    "盐雾试验": "耐盐雾腐蚀",
    "应力腐蚀": "应力腐蚀",
    "粉末检测": "粉末检测",
    "筛分粒度": "粉末检测",
    "粒度测试": "粉末检测",
    "电磁检测": "探伤",
    "超声波检验": "探伤",
    "热处理": "热处理制度",
    "塔形": "塔形",
    # dropped: services / research / non-acceptance
    "机加工": None,
    "金相制样": None,
    "失效分析": None,
    "横向项目": None,
    "全面性能": None,
    "外形尺寸": None,
    "外观质量": None,
    "表面状况": None,
    "厚度试验": None,
    "密度试验": None,
    "导热测试": None,
    "熔点": None,
    "热模拟试验": None,
    "化学定性": None,
    "扫描电镜(SEM)": None,
    "X射线衍射仪(XRD)": None,
    "X射线光电子能谱(XPS)": None,
    "原子力显微镜(AFM)": None,
    "XRD宏观织构": None,
    "电学性能": None,
    "液压试验": None,
    "缠绕试验": None,
    "杯突试验": None,
    "顶锻试验": None,
    "压溃试验": None,
    "铆接试验": None,
    "管壁收缩试验": None,
    "分离试验": None,
    "粘结试验": None,
    "疖状腐蚀": None,
    "氢脆试验": None,
    "渗氢试验": None,
}

# item canonicalization (regex -> canonical), applied in order
ITEM_RULES = [
    (r"抗拉强度|抗拉強度|Rm|UTS|σb|σ_b", "抗拉强度(Rm)"),
    (r"屈服强度|屈服強度|规定塑性延伸强度|规定非比例伸长应力|非比例伸长应力|残余伸长应力|RP0\.2|Rp0\.2|YS", "规定塑性延伸强度(Rp0.2)"),
    (r"断后伸长率|斷後伸長率|伸长率|A\d*D|A50", "断后伸长率(A)"),
    (r"断面收缩率|斷面收縮率|Z\b|ψ", "断面收缩率(Z)"),
    (r"冲击吸收功|冲击吸收能量|冲击韧性值|吸收能量", None),  # keep with KU/KV suffix, handled below
    (r"侧膨胀值|側膨脹值|LE\b", "侧膨胀值(LE)"),
    (r"剪切断面率|剪切斷面率|SFA", "剪切断面率(SFA)"),
    (r"硬度.*HBW|HBW", "布氏硬度(HBW)"),
    (r"硬度.*HRC|HRC", "洛氏硬度(HRC)"),
    (r"硬度.*HRB|HRB", "洛氏硬度(HRB)"),
    (r"硬度.*HRA|HRA", "洛氏硬度(HRA)"),
    (r"硬度.*HV|HV|显微硬度|显微维氏硬度", "维氏硬度(HV)"),
    (r"非金属夹杂物|夹杂物|夹杂", "非金属夹杂物"),
    (r"晶粒度|晶粒尺寸", "晶粒度"),
    (r"低倍组织|低倍评级|低倍", "低倍组织"),
    (r"高倍组织|高倍评级|显微组织|金相组织", "显微组织"),
    (r"铁素体", "铁素体"),
    (r"抗弯强度|弯曲强度|σbb|Rbb", "抗弯强度(Rbb)"),
    (r"KIC|K_?IC|平面应变断裂韧度|断裂韧度结果|KQ", "平面应变断裂韧度(KIC)"),
    (r"腐蚀速率|腐蚀率", "腐蚀速率"),
    (r"粒度分布D10", "粒度分布D10"),
    (r"粒度分布D50", "粒度分布D50"),
    (r"粒度分布D90", "粒度分布D90"),
    (r"松装密度", "松装密度"),
    (r"振实密度", "振实密度"),
    (r"流动性", "流动性"),
    (r"安息角", "安息角"),
    (r"球形度|球形率", "球形度"),
    (r"孔隙率", "孔隙率"),
    (r"费氏粒度", "费氏粒度"),
    (r"持久断后伸长率|持久.*伸长率", "断后伸长率(A)"),
    (r"持久断面收缩率|持久.*收缩率", "断面收缩率(Z)"),
    (r"蠕变总伸长率|蠕变总延伸率|At\b", "蠕变总伸长率(At)"),
    (r"蠕变残余伸长率|蠕变残余延伸率|Aper|eper", "蠕变残余伸长率(Aper)"),
    (r"蠕变塑性伸长率|蠕变塑性延伸率|Ap\b|ep\b", "蠕变塑性伸长率(Ap)"),
    (r"蠕变弹性伸长率|蠕变弹性延伸率|Ae\b|ee\b", "蠕变弹性伸长率(Ae)"),
    (r"蠕变初始塑性伸长率|初始塑性伸长率|Ai\b", "蠕变初始塑性伸长率(Ai)"),
    (r"蠕变伸长率|蠕变.*应变", "蠕变总伸长率(At)"),
    (r"抗压强度|压缩强度", "抗压强度(Rmc)"),
    (r"抗剪强度|剪切强度", "抗剪强度(τ)"),
    (r"弹性模量|杨氏模量", "弹性模量(E)"),
    (r"泊松比", "泊松比(μ)"),
    (r"热膨胀|线膨胀", "线膨胀系数(α)"),
]

DROP_ITEMS = {
    "试验温度", "試驗溫度", "试验时间", "試驗時間", "试样尺寸", "试样类型", "取样方向",
    "取样数量", "应力", "持久试验温度", "持久试验强度", "实际持久时间", "期望持续时间",
    "试验条件", "试验時間", "结果评定", "压头尺寸", "支棍间距", "试样宽度W", "试样厚度B",
    "压头位移", "溶液介质", "腐蚀试验条件", "腐蚀前表面观察", "腐蚀后表面观察",
    "测试电压", "测试电流", "理论换算寿命", "强化寿命测试目标值", "测试换算公式",
    "预置疲劳裂纹频率f", "预置疲劳裂纹最终阶段△K", "Fmax/FQ", "2.5(KQ/ RP0.2)2",
    "断裂韧度试验温度", "高温拉伸温度", "蠕变应力", "蠕变试验温度", "实际蠕变试验时间",
    "期望蠕变试验时间", "硬度试验条件", "压痕直径(D)", "压痕直径", "平均维氏硬度(HV)",
    "平均布氏硬度(HBW)", "流动性平均值", "松装密度平均值", "振实密度平均值", "安息角平均值",
    "其他元素单一", "其他元素总和", "≥10", "1.0-10", "0.10-1.0", "0.01-0.10", "0.001-0.01",
    "≤0.001", "大量", "中量", "少量", "微量", "痕量", "最大力Fmax", "最大力",
    "试验力", "负荷", "位移", "时间", "温度", "备注",
}

# feature-level item overrides / splits

ITEM_WHITELIST = {
    "化学成分": None,  # element pattern
    "气体分析": None,
    "室温拉伸": {"抗拉强度(Rm)", "规定塑性延伸强度(Rp0.2)", "断后伸长率(A)", "断面收缩率(Z)",
             "弹性模量(E)", "最大力(Fm)", "最大力Fm", "屈强比", "拉剪强度", "保证载荷",
             "试验极限载荷", "非比率伸长强度(σ0.2)"},
    "高温拉伸": {"抗拉强度(Rm)", "规定塑性延伸强度(Rp0.2)", "断后伸长率(A)", "断面收缩率(Z)",
             "弹性模量(E)", "最大力(Fm)", "屈强比", "非比率伸长强度(σ0.2)", "拉剪强度",
             "断裂位置", "线载荷"},
    "低温拉伸": {"抗拉强度(Rm)", "规定塑性延伸强度(Rp0.2)", "断后伸长率(A)", "断面收缩率(Z)",
             "弹性模量(E)", "最大力(Fm)", "拉脱强度", "断裂位置", "加载速率"},
    "高温光滑持久": {"断后伸长率(A)", "断面收缩率(Z)", "持久强度", "持久时间", "缺口试样试验时间(τ′)"},
    "蠕变": {"断后伸长率(A)", "断面收缩率(Z)", "蠕变总伸长率(At)", "蠕变弹性伸长率(Ae)",
           "蠕变残余伸长率(Aper)", "蠕变塑性伸长率(Ap)", "蠕变初始塑性伸长率(Ai)",
           "蠕变初始塑性延伸率(ei)", "蠕变延伸率(ef)", "总塑性应变(εtp)",
           "50h时的总塑性应变", "稳态蠕变速率(υ)"},
    "夏比冲击": {"冲击吸收能量(KV2)", "冲击吸收能量(KU2)", "冲击吸收能量(KW2)", "冲击吸收能量(KV8)",
             "侧膨胀值(LE)", "剪切断面率(SFA)", "艾氏冲击"},
    "布氏硬度": {"布氏硬度(HBW)"},
    "洛氏硬度": {"洛氏硬度(HRC)", "洛氏硬度(HRB)", "洛氏硬度(HRA)"},
    "维氏硬度": {"维氏硬度(HV)"},
    "弯曲": {"弯曲", "弯曲角度", "弯曲角", "弯模半径", "弯曲试验", "抗弯强度(Rbb)",
           "弹性模量(E)", "结合度试验"},
    "压扁试验": {"压扁", "压扁率", "压扁试验"},
    "扩口试验": {"扩口", "扩口率(Xd)", "顶芯角度", "扩口类型"},
    "低倍": {"低倍组织", "纵向流线", "宏观断口", "发纹", "发纹总条数", "发纹总长度",
           "每阶梯发纹条数", "每阶梯发纹总长度", "发纹最大长度", "蓝色阳极氧化"},
    "高倍组织": {"显微组织", "高倍组织", "表面污染层", "非金属夹杂物", "晶粒度", "铁素体",
             "脱碳层", "碳化物", "带状组织"},
    "显微组织": {"显微组织"},
    "非金属夹杂": {"非金属夹杂物"},
    "晶粒度": {"晶粒度", "晶粒尺寸"},
    "铁素体": {"铁素体"},
    "断裂韧性": {"平面应变断裂韧度(KIC)", "KQ", "JIC"},
    "裂纹扩展速率": {"裂纹扩展速率", "裂纹扩展速率表达式", "裂纹长度测量方法",
               "裂纹扩展试验控制方式", "裂纹扩展试验温度", "裂纹面取向"},
    "晶间腐蚀": {"晶间腐蚀", "晶间腐蚀-方法A", "晶间腐蚀-方法B", "晶间腐蚀-方法C",
             "晶间腐蚀-方法D", "晶间腐蚀-方法E", "晶间腐蚀-方法G", "腐蚀速率"},
    "均匀腐蚀": {"腐蚀速率", "腐蚀增重", "耐腐蚀性"},
    "点腐蚀": {"点腐蚀", "腐蚀速率"},
    "应力腐蚀": {"应力腐蚀"},
    "耐盐雾腐蚀": {"耐盐雾腐蚀", "腐蚀速率"},
    "压缩试验": {"抗压强度(Rmc)", "压缩模量", "变形量", "条件载荷PQ"},
    "剪切强度": {"抗剪强度(τ)", "拉剪强度", "剪切力", "剪切模量(G)"},
    "高周疲劳": {"疲劳寿命", "循环次数", "应力幅", "疲劳强度", "疲劳极限"},
    "低周疲劳": {"疲劳寿命", "循环次数", "应力幅", "疲劳强度", "疲劳极限"},
    "相变点": {"相变点", "β转变温度", "熔化温度", "δ相溶解温度", "相变温度", "DSC曲线"},
    "热膨胀": {"线膨胀系数(α)", "平均线膨胀系数"},
    "泊松比": {"泊松比(μ)"},
    "弹性模量": {"弹性模量(E)"},
    "粉末检测": {"粒度分布D10", "粒度分布D50", "粒度分布D90", "松装密度", "振实密度",
             "流动性", "安息角", "球形度", "孔隙率", "费氏粒度", "孔径渗透性", "非金属夹杂物"},
    "探伤": {"超声波检验", "电磁检测", "缺陷"},
    "热处理制度": {"固溶", "时效", "退火", "正火", "淬火", "回火"},
    "塔形": {"塔形", "塔形试验"},
}

HARDNESS_SPLIT = {
    "布氏硬度": "布氏硬度",
    "洛氏硬度": "洛氏硬度",
    "维氏硬度": "维氏硬度",
    "显微硬度": "维氏硬度",
    "显微维氏硬度": "维氏硬度",
    "渗氮层脆性": None,
}


def norm_text(s):
    s = str(s or "").strip()
    s = s.replace("（", "(").replace("）", ")").replace("，", ",")
    s = re.sub(r"\s+", " ", s)
    return s


def canon_item(raw, feature):
    v = norm_text(raw)
    if not v or v in DROP_ITEMS:
        return None, ""
    # chemistry / gas: element symbols
    if feature in ("化学成分", "气体分析"):
        m = re.match(r"^([A-Z][a-z]?)(?:\(.*\))?$", v)
        if m:
            return m.group(1), v
        if "余量" in v or "其他" in v:
            return "其他元素", v
        return None, v
    low = v.lower()
    for pat, target in ITEM_RULES:
        if re.search(pat, v, re.I):
            if target is None:
                m = re.search(r"(KU|KV|KW)\s*([0-9]+)?", v, re.I)
                if m:
                    return "冲击吸收能量(%s%s)" % (m.group(1).upper(), m.group(2) or "2"), v
                return "冲击吸收能量", v
            return target, v
    # keep short clean labels only
    if len(v) <= 20 and re.search(r"[\u4e00-\u9fffA-Za-z]", v):
        return v, v
    return None, v


def canon_method(code, name):
    c = norm_text(code)
    c = re.sub(r"\s+", " ", c)
    c = re.sub(r"(?i)\b(gb/t|gb|astm|iso|hb|jb/t|yb/t|gjb|jis|aws|ams|bs en|en|q/|ys/t|ej/t|nb/t|dl/t|hg/t|sy/t)\s*", lambda m: m.group(1).upper() + " ", c)
    c = re.sub(r"\s*-\s*", "-", c)
    if not c or c in ("-", "—", "差减法", "目视", "按图", "协商", "/", "无"):
        return None
    if len(c) < 4:
        return None
    if not re.search(r"(GB|ASTM|ISO|HB|JB|YB|GJB|JIS|AWS|AMS|BS|EN|Q/|YS|EJ|NB|DL|HG|SY)", c, re.I):
        return None
    return c


def main():
    wb = openpyxl.load_workbook(XLSX, data_only=True)
    ws = wb.active
    rows = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        it, code, name, feat = (norm_text(x) for x in (list(r) + ["", "", "", ""])[:4])
        if not it and not feat:
            continue
        rows.append((it, code, name, feat))

    cats = collections.defaultdict(lambda: {"items": [], "units": [], "aliases": [],
                                            "cues": [], "excludes": [], "source": "HT"})
    items_meta = {}
    methods = {}
    dropped_features = collections.Counter()
    dropped_items = collections.Counter()
    n_use = 0
    for it, code, mname, feat in rows:
        if feat not in FEATURE_MAP:
            dropped_features[feat] += 1
            continue
        cat = FEATURE_MAP[feat]
        if cat is None:
            dropped_features[feat] += 1
            continue
        canon, orig = canon_item(it, feat)
        if not canon:
            dropped_items[it] += 1
            continue
        # hardness split
        if feat == "硬度试验":
            if "HB" in canon:
                cat = "布氏硬度"
            elif "HR" in canon:
                cat = "洛氏硬度"
            elif "HV" in canon:
                cat = "维氏硬度"
            else:
                dropped_items[it] += 1
                continue
        # 高倍 split
        if feat == "高倍":
            if "夹杂" in canon:
                cat = "非金属夹杂"
            elif "晶粒" in canon:
                cat = "晶粒度"
            elif "铁素体" in canon:
                cat = "铁素体"
            elif "显微" in canon:
                cat = "显微组织"
            elif "低倍" in canon:
                cat = "低倍"
            elif canon in ("裂纹", "未熔合", "未焊透", "咬边", "气孔", "熔深"):
                dropped_items[it] += 1
                continue
        # 低倍 split
        if feat == "低倍":
            if "晶粒" in canon:
                cat = "晶粒度"
            elif "夹杂" in canon:
                cat = "非金属夹杂"
            elif "塔" in canon:
                cat = "塔形"
        allowed = ITEM_WHITELIST.get(cat, set())
        if allowed is not None and canon not in allowed:
            dropped_items[it] += 1
            continue
        if cat in ("化学成分", "气体分析") and not re.match(r"^[A-Z][a-z]?$", canon) and canon != "其他元素":
            dropped_items[it] += 1
            continue
        c = cats[cat]
        if canon not in c["items"]:
            c["items"].append(canon)
        meta = items_meta.setdefault(canon, {"name": canon, "aliases": [], "unit": "",
                                             "categories": []})
        if orig and orig != canon and orig not in meta["aliases"] and len(meta["aliases"]) < 8:
            meta["aliases"].append(orig)
        if cat not in meta["categories"]:
            meta["categories"].append(cat)
        unit = ""
        if re.search(r"MPa|Rm|Rp|ReH|抗拉|屈服|强度|应力|模量", canon):
            unit = "MPa"
        elif re.search(r"%|伸长率|收缩率|断面|延伸率", canon):
            unit = "%"
        elif re.search(r"J|冲击|吸收能量|KU|KV|KW", canon):
            unit = "J"
        elif "HBW" in canon:
            unit = "HBW"
        elif "HR" in canon:
            unit = canon.split("(")[-1].rstrip(")")
        elif "HV" in canon:
            unit = "HV"
        elif "mm" in canon:
            unit = "mm"
        meta["unit"] = unit or meta["unit"]
        mc = canon_method(code, mname)
        if mc:
            m = methods.setdefault(mc, {"code": mc, "name": name, "aliases": [], "categories": []})
            if mname and mname != m["name"] and mname not in m["aliases"] and len(m["aliases"]) < 5:
                m["aliases"].append(mname)
            if cat not in m["categories"]:
                m["categories"].append(cat)
        n_use += 1

    # category cues from names + feature aliases
    for cat, c in cats.items():
        c["aliases"] = [cat]
        c["cues"] = [cat]
        if cat == "化学成分":
            c["cues"] += ["化学成分", "化学分析", "元素含量"]
        if cat == "高温光滑持久":
            c["cues"] += ["持久", "持久试验", "蠕变持久"]
        if cat == "夏比冲击":
            c["cues"] += ["冲击", "冲击试验", "KV2", "KU2", "吸收能量"]
        if cat == "高倍组织":
            c["cues"] += ["高倍", "金相", "显微组织"]
        if cat == "低倍":
            c["cues"] += ["低倍", "酸蚀", "塔形"]
        c["units"] = sorted({items_meta[i]["unit"] for i in c["items"] if items_meta[i]["unit"]})

    # save
    os.makedirs(OUT, exist_ok=True)
    json.dump(cats, open(os.path.join(OUT, "category_items.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump({k: {"aliases": v["aliases"], "cues": v["cues"], "excludes": v["excludes"]}
               for k, v in cats.items()},
              open(os.path.join(OUT, "category_cues.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    base = {"schema_version": "ht.v1", "source": "HT项目大类检测项目方法对照表.xlsx",
            "categories": {k: {"name": k, "aliases": v["aliases"]} for k, v in cats.items()},
            "items": {("HT:" + k): {"code": "HT:" + k, "name": v["name"],
                                    "aliases": v["aliases"], "unit": v["unit"],
                                    "primary_category": (v["categories"] or [""])[0],
                                    "categories": v["categories"]}
                      for k, v in items_meta.items()},
            "methods": {k: {"code": k, "name": v["name"], "standard_no": k,
                            "aliases": v["aliases"], "primary_category": (v["categories"] or [""])[0],
                            "categories": v["categories"]}
                        for k, v in methods.items()},
            "stats": {"rows": len(rows), "used": n_use, "categories": len(cats),
                      "items": len(items_meta), "methods": len(methods)}}
    json.dump(base, open(os.path.join(OUT, "paike_vocab.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    report = ["# HT 词表清理报告", "",
              "源：`HT项目大类，检测项目，方法对照表.xlsx`（%d 行）" % len(rows), "",
              "## 结果", "",
              "| 指标 | 数量 |", "|---|---:|",
              "| 原始行 | %d |" % len(rows),
              "| 采用行 | %d |" % n_use,
              "| 类别 | %d |" % len(cats),
              "| 项目 | %d |" % len(items_meta),
              "| 方法 | %d |" % len(methods), "",
              "## 类别（项目数）", ""]
    for k in sorted(cats, key=lambda x: -len(cats[x]["items"])):
        report.append("- %s：%d" % (k, len(cats[k]["items"])))
    report += ["", "## 丢弃的原始大类（行数）", ""]
    for k, v in dropped_features.most_common(40):
        report.append("- %s：%d" % (k or "(空)", v))
    report += ["", "## 丢弃的项目 Top 40", ""]
    for k, v in dropped_items.most_common(40):
        report.append("- %s：%d" % (k, v))
    open(os.path.join(OUT, "CLEANING_REPORT.md"), "w", encoding="utf-8").write("\n".join(report))
    print(json.dumps(base["stats"], ensure_ascii=False))
    print("dropped features", len(dropped_features), "dropped items", len(dropped_items))


if __name__ == "__main__":
    main()
