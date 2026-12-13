#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build s3_categories/examples.jsonl from real document chunks.

Three cases:
  ex1 vocab hit (single table)          : 低倍
  ex2 vocab-missing category (unknown)  : 热处理制度
  ex3 multi-category mechanical table   : 室温拉伸/夏比冲击/断裂韧性/洛氏硬度 + unknown 热处理制度
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
INDEX = os.path.join(REPO, "V2", "data", "b1_183_index")
VOCAB = os.path.join(REPO, "V2", "backend", "services", "orchestration", "data", "v2_profile", "paike_vocab.json")
OUT = os.path.join(ROOT, "s3_categories", "examples.jsonl")


def load_chunks(doc, ids, html_limit=1400):
    path = os.path.join(INDEX, doc, "structure_chunks.json")
    chunks = json.load(open(path, encoding="utf-8"))["chunks"]
    by_id = {c["chunk_id"]: c for c in chunks}
    out = []
    for cid in ids:
        c = by_id[cid]
        item = {"chunk_id": c["chunk_id"], "type": c.get("chunk_type"),
                "title": c.get("title") or "", "text": c.get("text") or ""}
        if c.get("html"):
            item["html"] = str(c["html"])[:html_limit]
        out.append(item)
    return out


def vocab_subset(names):
    v = json.load(open(VOCAB, encoding="utf-8"))["categories"]
    return [{"name": n, "aliases": v.get(n, {}).get("aliases") or []} for n in names]


def checks():
    return {"all_chunks_exist": True, "no_duplicate": True,
            "unknown_separated": True, "cross_standard_valid": True}


def main():
    ex = []

    # ex1: vocab hit, single table (低倍)
    ex.append({
        "id": "ex1_vocab_hit",
        "doc_meta": {"doc_id": "如通锻件采购技术要求2024_07_26",
                     "title": "如通锻件采购技术要求", "standard_no": "", "scope": ""},
        "category_vocab": vocab_subset(["低倍", "化学成分", "晶粒度", "非金属夹杂"]),
        "chunks": load_chunks("如通锻件采购技术要求2024_07_26", ["TBL_00005"]),
        "expected": {
            "categories": [{"name": "低倍", "confidence": 0.92, "evidence": ["TBL_00005"],
                            "cross_standard": [], "reason": "表1 低倍组织合格级别"}],
            "unknown": [], "checks": checks(),
        },
    })

    # ex2: vocab-missing category -> unknown (热处理制度)
    ex.append({
        "id": "ex2_unknown_heat_treatment",
        "doc_meta": {"doc_id": "如通锻件采购技术要求2024_07_26",
                     "title": "如通锻件采购技术要求", "standard_no": "", "scope": ""},
        "category_vocab": vocab_subset(["低倍", "化学成分", "晶粒度", "非金属夹杂"]),
        "chunks": load_chunks("如通锻件采购技术要求2024_07_26", ["SEC_00009", "TBL_00010"]),
        "expected": {
            "categories": [],
            "unknown": [{"name": "热处理制度", "evidence": ["TBL_00010", "SEC_00009"],
                         "cross_standard": [], "reason": "表2 正火处理温度及保温时间 + 第5节热处理"}],
            "checks": checks(),
        },
    })

    # ex3: multi-category mechanical table (one table, several categories + unknown)
    ex.append({
        "id": "ex3_multi_category_table",
        "doc_meta": {"doc_id": "0Cr13Ni8Mo2Al技术条件",
                     "title": "0Cr13Ni8Mo2Al（PH13-8Mo）不锈钢棒材技术条件", "standard_no": "", "scope": ""},
        "category_vocab": vocab_subset(["室温拉伸", "夏比冲击", "断裂韧性", "洛氏硬度", "化学成分"]),
        "chunks": load_chunks("0Cr13Ni8Mo2Al技术条件", ["TBL_00016", "SEC_00015"]),
        "expected": {
            "categories": [
                {"name": "室温拉伸", "confidence": 0.93, "evidence": ["TBL_00016"],
                 "cross_standard": [], "reason": "表3 σb/σ0.2/δ/ψ 列"},
                {"name": "夏比冲击", "confidence": 0.9, "evidence": ["TBL_00016"],
                 "cross_standard": [], "reason": "表3 Aku 列"},
                {"name": "断裂韧性", "confidence": 0.85, "evidence": ["TBL_00016"],
                 "cross_standard": [], "reason": "表3 K1C 列"},
                {"name": "洛氏硬度", "confidence": 0.9, "evidence": ["TBL_00016"],
                 "cross_standard": [], "reason": "表3 HRC 列"},
            ],
            "unknown": [{"name": "热处理制度", "evidence": ["TBL_00016"],
                         "cross_standard": [], "reason": "表3 检验试样热处理制度列"}],
            "checks": checks(),
        },
    })

    # ex4: one inspection table -> many categories (siblings coexist)
    ex4_cats = ["化学成分", "布氏硬度", "洛氏硬度", "室温拉伸", "夏比冲击", "断裂韧性",
                "低倍", "非金属夹杂", "铁素体", "晶粒度", "探伤"]
    ex.append({
        "id": "ex4_many_categories_one_table",
        "doc_meta": {"doc_id": "0Cr13Ni8Mo2Al技术条件",
                     "title": "0Cr13Ni8Mo2Al（PH13-8Mo）不锈钢棒材技术条件", "standard_no": "", "scope": ""},
        "category_vocab": vocab_subset(ex4_cats),
        "chunks": load_chunks("0Cr13Ni8Mo2Al技术条件", ["TBL_00051"]),
        "expected": {
            "categories": [
                {"name": n, "confidence": 0.9, "evidence": ["TBL_00051"], "cross_standard": [],
                 "reason": "表8 检验项目：%s" % n} for n in ex4_cats
            ],
            "unknown": [], "checks": checks(),
        },
    })

    # ex5: 显微组织 vs 高倍组织 (siblings coexist)
    ex.append({
        "id": "ex5_micro_vs_macro",
        "doc_meta": {"doc_id": "137_WSTY2208", "title": "GH4169 合金热轧和锻制棒材技术条件",
                     "standard_no": "", "scope": ""},
        "category_vocab": vocab_subset(["显微组织", "高倍组织", "晶粒度", "低倍"]),
        "chunks": load_chunks("137_WSTY2208", ["SEC_00030", "SEC_00031", "SEC_00056"]),
        "expected": {
            "categories": [
                {"name": "高倍组织", "confidence": 0.9, "evidence": ["SEC_00030", "SEC_00056"],
                 "cross_standard": [], "reason": "3.6 高倍组织 + 4.4.7 高倍组织检验"},
                {"name": "显微组织", "confidence": 0.9, "evidence": ["SEC_00031"],
                 "cross_standard": [], "reason": "3.6.1 显微组织（高倍组织下的子项）"},
            ],
            "unknown": [], "checks": checks(),
        },
    })

    # ex6: 组合持久 vs 高温光滑持久 (same table, both categories)
    ex.append({
        "id": "ex6_combined_vs_smooth_creep",
        "doc_meta": {"doc_id": "137_WSTY2208", "title": "GH4169 合金热轧和锻制棒材技术条件",
                     "standard_no": "", "scope": ""},
        "category_vocab": vocab_subset(["组合持久", "高温光滑持久", "缺口持久", "室温拉伸"]),
        "chunks": load_chunks("137_WSTY2208", ["SEC_00027", "TBL_00028"]),
        "expected": {
            "categories": [
                {"name": "组合持久", "confidence": 0.88, "evidence": ["TBL_00028", "SEC_00027"],
                 "cross_standard": [], "reason": "表3 含光滑/缺口持久；3.4.2 允许光滑缺口组合试样"},
                {"name": "高温光滑持久", "confidence": 0.9, "evidence": ["TBL_00028"],
                 "cross_standard": [], "reason": "表3 持久性能 光滑试样 τh/δ"},
            ],
            "unknown": [], "checks": checks(),
        },
    })

    with open(OUT, "w", encoding="utf-8") as f:
        for e in ex:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print("wrote", OUT, "examples", len(ex))
    for e in ex:
        print(" ", e["id"], "chunks", len(e["chunks"]), "vocab", len(e["category_vocab"]))


if __name__ == "__main__":
    main()
