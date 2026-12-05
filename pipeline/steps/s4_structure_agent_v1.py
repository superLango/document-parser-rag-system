#!/usr/bin/env python3
"""S4 Agent evidence over structure-aware chunk index.

The model reads chunk_id/text/html directly (no retrieval), selects relevant
chunk_ids for each category, then the package records chunk evidence.
"""
import argparse
import json
import os
import pathlib
import re
import time
import urllib.request

API = os.environ.get("EXTRACT_LLM_URL", "http://127.0.0.1:9988/v1/chat/completions")
MODEL = "Qwen3.6-35B-A3B-NVFP4"


def call_llm(system, user, timeout=600):
    payload = {"model": MODEL,
               "messages": [{"role": "system", "content": system},
                            {"role": "user", "content": user}],
               "temperature": 0, "max_tokens": 4096,
               "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(API, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        d = json.loads(resp.read().decode("utf-8"))
    return (d["choices"][0]["message"].get("content") or "",
            round(time.time() - t0, 1), d.get("usage") or {})


def parse_json(raw):
    raw = (raw or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        o = json.loads(raw)
        return o if isinstance(o, dict) else None
    except Exception:
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            try:
                o = json.loads(m.group(0))
                return o if isinstance(o, dict) else None
            except Exception:
                return None
    return None



def recall_document_common(chunks, standard_info=None):
    """Recall document-level metadata once, before category evidence.

    The result is the authoritative source for main grade / standard identity.
    Category evidence never invents these values.
    """
    doc_chunks = [c for c in chunks if c.get("chunk_type") == "section"]
    if not doc_chunks:
        doc_chunks = chunks[:6]
    # Document headers/material declarations often live in the first tables.
    tables = [c for c in chunks if c.get("chunk_type") == "table"][:3]
    seen = set()
    merged = []
    for c in doc_chunks + tables:
        cid = c.get("chunk_id")
        if cid and cid not in seen:
            seen.add(cid)
            merged.append(c)
    doc_chunks = merged[:6]
    payload = []
    for c in doc_chunks:
        text = c.get("text") or ""
        if c.get("chunk_type") == "table" and not text:
            ir = c.get("table_ir") or {}
            parts = []
            for row in ir.get("rows") or []:
                parts.extend(str(cell.get("text") or "") for cell in row)
            text = " ".join(parts)
            if not text:
                text = re.sub(r"<[^>]+>", " ", str(c.get("html") or ""))
        payload.append({
            "chunk_id": c.get("chunk_id"),
            "title": c.get("title") or "",
            "section_path": c.get("section_path") or "",
            "text": text[:2500],
        })
    prompt = """你是材料标准文档的文档级信息抽取器。
只从给定文档标题、范围和前几节中抽取文档级信息。
不要猜，不要从成分描述推断牌号，不要输出示例值。
找不到的字段留空。

输出 JSON：
{
  "standard_name": "",
  "standard_number": "",
  "material_grades": [
    {"value": "", "chunk_id": "", "evidence": ""}
  ],
  "scope": "",
  "product_form": ""
}

规则：
1. 只抽文档明确声明的主题材料牌号。
2. 牌号必须能在对应 chunk 原文中找到。
3. 多个主题牌号就返回多个。
4. 只有成分描述、没有牌号时返回空数组。
5. 标准名称和标准编号只取文档明确写出的内容。
6. 输入可能包含首页/封面表格；表格中的 MATERIAL、材料、牌号、COMPONENT 行必须阅读。
7. 不要因为信息在表格而不是段落中就忽略它。
8. 不要输出 JSON 之外的内容。

已知标准信息（来自 S3）：
%s

文档块：
%s""" % (json.dumps(standard_info or {}, ensure_ascii=False), json.dumps(payload, ensure_ascii=False))
    raw, secs, usage = call_llm("你是文档级元信息抽取器。", prompt)
    obj = parse_json(raw) or {}
    byid = {c.get("chunk_id"): c for c in doc_chunks}

    def find_chunk(value):
        value = str(value or "").strip()
        if not value:
            return ""
        for cid, c in byid.items():
            hay = str(c.get("title") or "") + " " + str(c.get("text") or "")
            if value in hay:
                return cid
        return ""

    grades = []
    for item in obj.get("material_grades") or []:
        if isinstance(item, str):
            item = {"value": item}
        if not isinstance(item, dict):
            continue
        value = str(item.get("value") or "").strip()
        cid = str(item.get("chunk_id") or "").strip()
        if cid not in byid:
            cid = find_chunk(value)
        if value and cid:
            grades.append({"value": value, "chunk_id": cid, "scope": "document"})
    # dedupe by value
    seen = set()
    grades = [g for g in grades if not (g["value"] in seen or seen.add(g["value"]))]

    def meta(field):
        value = str(obj.get(field) or "").strip()
        return {"value": value, "chunk_id": find_chunk(value)} if value else {}

    common = {
        "standard_name": meta("standard_name"),
        "standard_number": meta("standard_number"),
        "material_grades": grades,
        "scope": str(obj.get("scope") or "").strip(),
        "product_form": str(obj.get("product_form") or "").strip(),
    }
    grade_package = {
        "mode": "document" if len(grades) == 1 else ("multiple" if len(grades) > 1 else "none"),
        "items": grades,
    }
    return common, grade_package, {"secs": secs, "usage": usage}




def _table_family(c):
    title = str(c.get("title") or "")
    section = str(c.get("section_path") or "")
    rows = (c.get("table_ir") or {}).get("rows") or []
    heads = []
    for row in rows[:3]:
        heads.extend(str((x or {}).get("text") if isinstance(x, dict) else x or "") for x in row)
    header = " ".join(heads)
    blob = title + " " + section + " " + header
    fams = set()
    element_heads = [x for x in heads if re.fullmatch(r"[A-Z][a-z]?", x.strip())]
    # 化学表按“表头元素列/表头化学措辞”判断，不能因为附录描述里出现“化学成分”就把室温表当成分表
    if (re.search(r"化学成分|质量分数|composition|constituent|element", title + " " + header, re.I)
            or len(element_heads) >= 3):
        fams.add("composition")
    tensile = bool(re.search(r"抗拉强度|规定非比例延伸|规定比例延伸|断后伸长|断面收缩|tensile|elongation|reduction", blob, re.I))
    has_temp = bool(re.search(r"试验温度|温度|temperature", header, re.I))
    persistent = bool(re.search(r"持久|蠕变|RUPT|SR_LIFE|creep|stress rupture", blob, re.I))
    if persistent:
        fams.add("persistent")
    if tensile and has_temp:
        fams.add("high")
    elif tensile:
        fams.add("room")
    if has_temp and persistent:
        fams.add("high")
    return fams


def _category_family(cat):
    cat = str(cat or "")
    if "化学" in cat:
        return "composition"
    if "室温" in cat or ("拉伸" in cat and "高温" not in cat):
        return "room"
    if "高温" in cat:
        return "high"
    if "持久" in cat or "蠕变" in cat:
        return "persistent"
    return ""


def _table_compatible(cat, c):
    fam = _table_family(c)
    if not fam:
        return True
    want = _category_family(cat)
    if not want:
        return True
    return want in fam


def _find_vocab_file(name):
    candidates = [
        pathlib.Path(__file__).parents[2] / "fanout" / name,
        pathlib.Path("/home/grainuser/doc_parse_v2/fanout") / name,
        pathlib.Path(__file__).parents[2] / "impl" / "config" / name,
        pathlib.Path(__file__).parents[1] / "config" / name,
        pathlib.Path(r"F:\hanson\doc_parse\extract_doc\V2\impl\config") / name,
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def _load_paike_vocab():
    p = _find_vocab_file("paike_vocab.json")
    if not p:
        return {}, {}
    try:
        return json.loads(p.read_text(encoding="utf-8")), json.loads(
            (_find_vocab_file("paike_category_fields.json") or pathlib.Path()).read_text(encoding="utf-8")
        ) if _find_vocab_file("paike_category_fields.json") else {}
    except Exception:
        return {}, {}


def _category_item_vocab(vocab, fields, category):
    cat = str(category or "")
    cats = vocab.get("categories") or {}
    info = cats.get(cat)
    if not info:
        for key, val in cats.items():
            aliases = val.get("aliases") or []
            if cat == key or cat in aliases or any(a in cat or cat in a for a in aliases):
                info = val
                break
    if not info:
        for key, val in (vocab.get("legacy_views") or {}).items():
            if key == cat or cat in (val.get("categories") or []):
                info = val
                break
    items = vocab.get("items") or {}
    names = []
    for code in (info or {}).get("item_codes") or []:
        it = items.get(code) or {}
        name = str(it.get("name") or "").strip()
        if name and name not in names:
            names.append(name)
    fld = (fields or {}).get(cat) or {}
    if not names:
        for x in fld.get("look_for") or []:
            x = str(x).strip()
            if x and x not in names:
                names.append(x)
    return names[:120]


def category_special_requirements(category):
    """Category requirements composed from the existing Paike vocabulary."""
    vocab, fields = _load_paike_vocab()
    cat = str(category or "")
    item_vocab = _category_item_vocab(vocab, fields, cat)
    rules = []
    if item_vocab:
        rules.append({
            "rule_id": "ITEM_VOCAB",
            "priority": "must",
            "requirement": "以下为当前类别从已有项目词表中筛选出的项目；项目名称和列组必须优先与该词表语义匹配，词表无匹配时才使用原文名称。",
            "vocabulary": item_vocab,
        })
    rules.append({
        "rule_id": "COLUMN_GROUP_PLAN",
        "priority": "must",
        "requirement": "按当前类别 ITEM_VOCAB 识别项目/指标列组；计划中声明当前类别使用的列组，不得把其他类别列组写成当前类别。",
        "vocabulary": item_vocab,
    })
    rules.append({
        "rule_id": "GRADE_AXIS",
        "priority": "must",
        "requirement": "若表格存在牌号/材料/钢号/状态等行或列，必须声明 grade_axis；按牌号拆分行，不得把多个牌号拼接成一个值。",
    })
    rules.append({
        "rule_id": "SAMPLING_PLAN",
        "priority": "must",
        "requirement": "生成取样计划或字段证据：识别取样数量/位置/方向/说明；只写原文明确给出的值，没有明确值就留空，不得用 gaps 占位。",
        "fields": ["取样数量", "取样位置", "取样方向", "取样说明"],
    })
    ndt_terms = ("无损", "探伤", "超声", "磁粉", "渗透", "UT", "MT", "PT", "NDT")
    if any(x.lower() in cat.lower() for x in ndt_terms):
        rules.append({
            "rule_id": "NDT_MATRIX_PLAN",
            "priority": "must",
            "requirement": "若表存在区域/检查方/方法/缺陷类型/质量等级等轴，必须生成 matrix_plan；按轴展开，脚注符号不能作为标准要求，需回查附加说明。",
        })
    return rules

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks", required=True)
    ap.add_argument("--categories", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-items", type=int, default=8)
    a = ap.parse_args()
    chunks = json.loads(pathlib.Path(a.chunks).read_text(encoding="utf-8"))["chunks"]
    cat_obj = json.loads(pathlib.Path(a.categories).read_text(encoding="utf-8"))
    cats = cat_obj["categories"]
    byid = {c["chunk_id"]: c for c in chunks}
    common, grades, doc_meta_usage = recall_document_common(chunks, cat_obj.get("standard_info") or {})
    print(json.dumps({"document_meta": common, "usage": doc_meta_usage}, ensure_ascii=False), flush=True)
    index_text = "\n\n".join(
        "[%s] type=%s title=%s\n%s%s" % (
            c["chunk_id"], c.get("chunk_type"), c.get("title", ""),
            (c.get("text") or "")[:2200],
            ("\nHTML:" + str(c.get("html") or "")[:2200]) if c.get("html") else "")
        for c in chunks)
    # 强制取样召回：取样要求常在正文条款，而不仅在接受表里。
    sampling_chunks = []
    sampling_terms = (
        "取样", "取样数量", "取样位置", "取样方向", "试样", "试环",
        "每批", "每炉", "每熔炼", "每个锻件", "切取样坯", "制样",
        "sampling", "sample", "per heat", "per batch", "each product",
        "test ring", "specimen",
    )
    for c in chunks:
        blob = ((c.get("title") or "") + " " + (c.get("text") or "") +
                " " + " ".join(" ".join(p) for p in ((c.get("table_ir") or {}).get("header_paths") or [])))
        if any(x.lower() in blob.lower() for x in sampling_terms):
            sampling_chunks.append(c)
    out = []
    for cat in cats:
        prompt = """你是标准文档取证 Agent，直接阅读结构感知索引，不检索。
结构块已按章节/条款/表格聚合，表格保留 HTML。
请只选择与当前类别直接相关的 chunk_id，最多 %d 个。
必须遵守：
1. 需要数值/验收值的类别必须选择 table chunk；
2. 方法条款只能作为辅助，不能替代表格；
3. 低倍/晶粒度/无损检测/探伤只选本类别条款或表，不能选其他类别表；
4. 若当前类别主数据表没有试验方法或取样字段，必须把检验项目表、取样表、方法表或方法/取样条款作为 support 证据选入；
5. support 证据必须有本类别关联，不能选无关类别表；
6. 主数据表优先，support 表次之；
7. 找不到就返回空数组。
只输出 JSON：{"chunk_ids":["..."]}

当前类别：%s

结构索引：
%s""" % (a.max_items, cat, index_text)
        raw, secs, usage = call_llm("你是标准文档结构索引取证 Agent。", prompt)
        obj = parse_json(raw) or {}
        def norm_id(x):
            s = str(x or "").strip()
            s = re.sub(r"^[\s`'\"\[\]]+", "", s)
            s = re.sub(r"[\s`'\"\[\]]+$", "", s)
            return s
        ids = []
        for x in (obj.get("chunk_ids") or []):
            cid = norm_id(x)
            if cid in byid and cid not in ids:
                ids.append(cid)
        ids = ids[:a.max_items]
        # 过滤模型选错类别的数据表（如把室温表选进化学成分/高温类别）
        ids = [cid for cid in ids
               if not (byid.get(cid, {}).get("chunk_type") == "table"
                       and not _table_compatible(cat, byid[cid]))]
        # 表级确定性召回：模型漏选时，用类别词表/表头内容补召回数据表。
        vocab, fields = _load_paike_vocab()
        cat_terms = [cat] + _category_item_vocab(vocab, fields, cat)
        cat_terms = [str(x) for x in cat_terms if str(x).strip()]
        table_candidates = []
        for c in chunks:
            if c.get("chunk_type") != "table" or c.get("chunk_id") in ids:
                continue
            if not _table_compatible(cat, c):
                continue
            ti = c.get("table_ir") or {}
            row_text = " ".join(
                " ".join(str((x or {}).get("text") if isinstance(x, dict) else x or "") for x in row)
                for row in (ti.get("rows") or []))
            blob = ((c.get("title") or "") + " " + (c.get("text") or "") + " " +
                    str(c.get("html") or "") + " " + row_text + " " +
                    " ".join(" ".join(p) for p in (ti.get("header_paths") or [])))
            hits = sum(1 for term in cat_terms if term and term.lower() in blob.lower())
            if cat.lower() in blob.lower() or hits >= 2:
                table_candidates.append((hits, len(blob), c.get("chunk_id")))
        table_candidates.sort(reverse=True)
        for _, _, cid in table_candidates[:6]:
            if cid in byid and cid not in ids:
                ids.append(cid)
        # 附录/资料性附录中的同类数据表也要召回
        for c in chunks:
            if c.get("chunk_type") != "table" or c.get("chunk_id") in ids:
                continue
            if not _table_compatible(cat, c):
                continue
            title = str(c.get("title") or "")
            section = str(c.get("section_path") or "")
            if not re.search(r"表\s*[A-Z]\.\d|附录|资料性附录", title + " " + section):
                continue
            ti = c.get("table_ir") or {}
            row_text = " ".join(
                " ".join(str((x or {}).get("text") if isinstance(x, dict) else x or "") for x in row)
                for row in (ti.get("rows") or []))
            blob = title + " " + section + " " + str(c.get("text") or "") + " " + row_text
            hits = sum(1 for term in cat_terms if term and term.lower() in blob.lower())
            annex_match = (
                ("室温" in section and "室温" in cat) or
                ("化学成分" in section and "化学" in cat) or
                ("力学性能" in section and any(k in cat for k in ("拉伸", "冲击", "硬度", "弯曲", "持久", "蠕变")))
            )
            if cat.lower() in blob.lower() or hits >= 2 or annex_match:
                ids.append(c.get("chunk_id"))
        evidence = []
        for cid in ids:
            c = byid[cid]
            kind = "table" if c.get("chunk_type") == "table" else "clause"
            evidence.append({"block_id": cid, "chunk_id": cid, "source": "category",
                             "role": "data" if kind == "table" else "supplement",
                             "kind": kind, "table_ir": c.get("table_ir"),
                             "used_for_fields": (["项目名称", "标准要求", "单位", "试验方法"] if kind == "table" else ["标准要求", "试验方法"]),
                             "quote": (c.get("title") or c.get("text") or "")[:200]})
        ranked = sorted(
            sampling_chunks,
            key=lambda c: (
                0 if cat in ((c.get("title") or "") + " " + (c.get("text") or "")) else 1,
                len(c.get("text") or ""),
            ),
        )
        ids_set = {e["chunk_id"] for e in evidence}
        for c in ranked[:3]:
            if c["chunk_id"] in ids_set:
                continue
            kind = "table" if c.get("chunk_type") == "table" else "clause"
            evidence.append({
                "block_id": c["chunk_id"], "chunk_id": c["chunk_id"],
                "source": "sampling", "role": "supplement", "kind": kind,
                "table_ir": c.get("table_ir"),
                "used_for_fields": ["取样数量", "取样位置", "取样方向", "取样说明"],
                "quote": (c.get("title") or c.get("text") or "")[:200],
            })
        out.append({"category": cat, "status": "retrieval",
                    "evidence": evidence, "field_evidence": {}, "gaps": [],
                    "cross_standard": [],
                    "special_requirements": category_special_requirements(cat)})
        print(json.dumps({"category": cat, "chunks": ids, "secs": secs}, ensure_ascii=False), flush=True)
    package = {"schema_version": "s4.package.v2", "doc_id": pathlib.Path(a.chunks).stem,
               "grades": grades,
               "categories": out, "common": common}
    pathlib.Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(a.out).write_text(json.dumps(package, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
