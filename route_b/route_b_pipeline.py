import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import requests

ROOT = pathlib.Path(os.environ.get("EXTRACT_BASE", pathlib.Path(__file__).resolve().parents[1]))
API = os.environ.get("EXTRACT_LLM_URL", "http://127.0.0.1:9988/v1/chat/completions")
MODEL = "Qwen3.6-35B-A3B-NVFP4"
FIELDS = ["材料牌号", "项目名称", "标准要求", "单位", "试验方法", "尺寸厚度",
          "试样状态", "取样位置", "取样方向", "试验温度", "取样数量", "取样说明"]
SUPP_FIELDS = {"材料牌号", "试验方法", "取样数量", "取样位置", "取样方向", "取样说明", "试验温度"}
_CONSTRAINTS = None
_VOCAB = None


def _norm_item(s):
    return re.sub(r"[\s\-_/()（）\[\]{}.,，。:：;；]+", "", str(s or "")).lower()


def category_item_vocab(category):
    global _VOCAB
    if _VOCAB is None:
        try:
            _VOCAB = json.loads((ROOT / "fanout" / "paike_vocab.json").read_text(encoding="utf-8"))
        except Exception:
            _VOCAB = {}
    cat = (_VOCAB.get("categories") or {}).get(str(category or ""))
    if not cat:
        return set()
    items = _VOCAB.get("items") or {}
    out = set()
    for code in cat.get("item_codes") or []:
        it = items.get(code) or {}
        for name in [it.get("name")] + list(it.get("aliases") or []):
            n = _norm_item(name)
            if n:
                out.add(n)
    return out


def category_constraints(category):
    global _CONSTRAINTS
    if _CONSTRAINTS is None:
        try:
            _CONSTRAINTS = json.loads((ROOT / "fanout" / "category_constraints.json").read_text(encoding="utf-8"))
        except Exception:
            _CONSTRAINTS = {}
    return _CONSTRAINTS.get(str(category or ""), {})


_CN_NUM = {"一":1,"二":2,"两":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9,"十":10}


def _parse_num(s):
    s = str(s or "").strip()
    if s.isdigit():
        return int(s)
    if len(s) == 1 and s in _CN_NUM:
        return _CN_NUM[s]
    if s == "十一":
        return 11
    if s.startswith("十") and len(s) == 2 and s[1] in _CN_NUM:
        return 10 + _CN_NUM[s[1]]
    return 0


def normalize_sampling_quantity(value):
    text = re.sub(r"\s+", "", str(value or ""))
    if not text:
        return ""
    m = re.search(r"每(批|炉|卷|盘|张|根|支|件)(?:任取|取|各取)?(\d+|[一二两三四五六七八九十]+)(张|卷|盘|份|个|根|支|件|块|组)?", text)
    if m:
        base, n_txt, unit = m.group(1), m.group(2), m.group(3) or "个"
        n = _parse_num(n_txt)
        if n:
            per = re.search(r"每(?:张|卷|盘|根|支|件)(?:各|取|各取)?(\d+|[一二两三四五六七八九十]+)(?:个|根|支)?(?:试样|试片)?", text)
            if per:
                pn = _parse_num(per.group(1))
                if pn:
                    n *= pn
                    unit = "个"
            return f"{n}{unit}/{base}"
    return text


def sanitize_supplement(field, value):
    v = str(value or "").strip()
    if not v:
        return ""
    if field == "取样数量":
        v = normalize_sampling_quantity(v)
        if len(v) > 100 or "。" in v:
            return ""
        if not re.search(r"\d|每|一|两|二|三|四|五|六|七|八|九|十|份|个|根|支|张|卷|盘|批", v):
            return ""
    if field == "取样说明":
        if len(v) > 300 or "。" in v:
            return ""
        if re.search(r"应符合|应满足|按表|按第|本规范|本标准", v):
            return ""
        if re.match(r"^(见|按|符合)\s*\d", v):
            return ""
    return v


METHOD_RE = re.compile(r"(?:GB/T|GB|GJB|ASTM|ISO|JB/T|YS/T|EN|DIN|JIS)\s*[A-Z]?\s*\d+(?:\.\d+)*", re.I)


def resolve_method(value, method_clauses, chunks=None, category=""):
    v = str(value or "").strip()
    if not v:
        return ""
    stds = METHOD_RE.findall(v)
    if len(stds) == 1:
        return stds[0]
    if len(stds) > 1:
        cat = str(category or "")
        keys = [k for k in re.findall(r"[\u4e00-\u9fff]{2,}", cat) if k not in ("试验", "性能", "拉伸")]
        if "高温" in cat:
            keys.append("高温")
        if "持久" in cat:
            keys.append("持久")
        if "室温" in cat:
            keys.append("室温")
        best = ""
        best_score = -1
        for std in stds:
            score = 0
            for c in (chunks or {}).values():
                text = str(c.get("text") or "") + " " + str(c.get("title") or "")
                if std in text:
                    sc = sum(1 for k in keys if k and k in text)
                    if "持久" in cat and "持久" in text:
                        sc += 5
                    if "高温" in cat and "高温" in text:
                        sc += 2
                    if "室温" in cat and "室温" in text:
                        sc += 3
                    score = max(score, sc)
            if score > best_score:
                best_score = score
                best = std
        return best
    refs = re.findall(r"(\d+(?:\.\d+)+)", v)
    if not refs:
        return ""
    cat = str(category or "")
    cat_keys = [k for k in re.findall(r"[\u4e00-\u9fff]{2,}", cat) if k not in ("试验", "性能", "拉伸")]
    if "高温" in cat:
        cat_keys.append("高温")
    if "室温" in cat:
        cat_keys.append("室温")
    if "持久" in cat:
        cat_keys.append("持久")
    best = None
    best_score = -1
    for mref in refs:
        ref = mref
        candidates = []
        for mc in method_clauses or []:
            text = str(mc.get("text") or "")
            title = str(mc.get("title") or "")
            if ref in text or ref in title:
                candidates.append(text + " " + title)
        for c in (chunks or {}).values():
            if c.get("chunk_type") != "section":
                continue
            text = str(c.get("text") or "") + " " + str(c.get("title") or "")
            if ref in text:
                candidates.append(text)
        for text in candidates:
            pos = text.find(ref)
            m = METHOD_RE.search(text, max(0, pos)) if pos >= 0 else METHOD_RE.search(text)
            if not m:
                continue
            score = sum(1 for k in cat_keys if k and k in text)
            if score > best_score or best is None:
                best_score = score
                best = m.group(0)
    return best or ""


def preferred_method(category, chunks):
    cat = str(category or "")
    keys = [k for k in re.findall(r"[\u4e00-\u9fff]{2,}", cat) if k not in ("试验", "性能", "拉伸")]
    for k in ("高温", "室温", "持久", "拉伸", "冲击", "硬度", "弯曲", "蠕变", "化学", "探伤"):
        if k in cat and k not in keys:
            keys.append(k)
    best = ""
    best_score = -1
    for c in (chunks or {}).values():
        if c.get("chunk_type") != "section":
            continue
        title = str(c.get("title") or "")
        if re.search(r"规范性引用文件|参考文献|目次|前言", title):
            continue
        text = str(c.get("text") or "")
        for k in keys:
            pos = text.find(k)
            if pos < 0:
                continue
            mm = METHOD_RE.search(text, pos)
            if not mm:
                continue
            ctx = text[pos:mm.start()]
            score = sum(1 for kk in keys if kk in ctx)
            if "持久" in cat and "持久" in ctx:
                score += 5
            if score > best_score:
                best_score = score
                best = mm.group(0)
    return best


def _support_labels(category):
    cat = str(category or "")
    if "化学" in cat:
        return ["化学成分", "化学分析"]
    if any(k in cat for k in ("拉伸", "冲击", "硬度", "弯曲", "蠕变", "持久", "疲劳", "压缩", "剪切")):
        return ["力学性能", "力学", "室温力学性能", "高温力学性能"]
    if "低倍" in cat:
        return ["低倍组织", "低倍"]
    if "无损" in cat or "探伤" in cat:
        return ["无损检验", "无损检测", "探伤"]
    return [cat]


def auto_support_fields(category, support, chunks):
    labels = _support_labels(category)
    out = {}
    for st in support or []:
        c = chunks.get(str(st.get("table_id") or "")) or {}
        rows = (c.get("table_ir") or {}).get("rows") or []
        if not rows:
            continue
        header = [str((x or {}).get("text") if isinstance(x, dict) else x or "").strip() for x in rows[0]]
        for row in rows[1:]:
            cells = [str((x or {}).get("text") if isinstance(x, dict) else x or "").strip() for x in row]
            if not cells or not any(lbl in cells[0] for lbl in labels):
                continue
            method_col = next((i for i, h in enumerate(header) if "方法" in h), None)
            sampling_col = next((i for i, h in enumerate(header) if "取样" in h), None)
            if method_col is not None and method_col < len(cells) and cells[method_col]:
                mv = resolve_method(cells[method_col], [], chunks, category)
                if mv:
                    out.setdefault("试验方法", mv)
            if sampling_col is not None and sampling_col < len(cells) and cells[sampling_col]:
                raw_sv = cells[sampling_col]
                parts = [x.strip() for x in re.split(r"[。；;]", raw_sv) if x.strip()]
                qty = ""
                pos = ""
                for part in parts:
                    if re.search(r"每批|每卷|每盘|每张|每炉|每根|每支|份|个试", part) and re.search(r"\d|份|个", part):
                        qty = qty or part
                    elif re.search(r"端部|位置|宽度|厚度|纵向|横向|方向|试样", part):
                        pos = pos or part
                if not qty and parts:
                    qty = parts[0]
                if not pos and len(parts) > 1:
                    pos = parts[1]
                sv = sanitize_supplement("取样数量", qty)
                if sv:
                    out.setdefault("取样数量", sv)
                sp = sanitize_supplement("取样位置", pos)
                if sp:
                    out.setdefault("取样位置", sp)
            break
    return out


def parse_ndt_clauses(chunks):
    out = []
    seen = set()
    for c in (chunks or {}).values():
        if c.get("chunk_type") != "section":
            continue
        title = str(c.get("title") or "")
        if re.search(r"规范性引用文件|参考文献|目次|前言", title):
            continue
        text = str(c.get("text") or "")
        if not re.search(r"探伤|无损检测", text):
            continue
        for sent in re.split(r"[。；;]", text):
            if not re.search(r"超声|涡流|射线|磁粉|渗透|UT|RT|MT|PT|探伤", sent):
                continue
            if len(METHOD_RE.findall(sent)) >= 3 or re.search(r"金属材料|包装|标志|运输|贮存", sent):
                continue
            if re.search(r"不合格|判该批|允许供方", sent):
                continue
            m = re.search(r"(超声波|涡流|射线|磁粉|渗透|超声|X射线|γ射线)", sent)
            if not m:
                continue
            base = m.group(1)
            item = base + "探伤"
            mstd = METHOD_RE.search(sent)
            method = mstd.group(0) if mstd else ""
            key = (item, method)
            if key in seen:
                continue
            seen.add(key)
            req = sent.strip()
            mreq = re.search(r"(人工标准缺陷[^。；]*|应符合[^。；]*)", req)
            if mreq:
                req = mreq.group(1).strip()
            qty = ""
            if "逐根" in sent:
                qty = "逐根"
            else:
                mq = re.search(r"(每批[^。；]*|每炉[^。；]*|每卷[^。；]*)", sent)
                if mq:
                    qty = mq.group(1).strip()
            out.append({"材料牌号": "", "项目名称": item, "标准要求": req, "单位": "",
                        "试验方法": method, "尺寸厚度": "", "试样状态": "", "取样位置": "",
                        "取样方向": "", "试验温度": "", "取样数量": qty, "取样说明": ""})
    best = {}
    for rec in out:
        req = str(rec.get("标准要求") or "")
        score = 0
        if "应符合" in req:
            score += 5
        if "验收" in req:
            score += 3
        if rec.get("试验方法"):
            score += 2
        if rec.get("取样数量"):
            score += 1
        if len(req) > 250:
            score -= 10
        item = rec.get("项目名称") or ""
        if item not in best or score > best[item][0]:
            best[item] = (score, rec)
    return [x[1] for x in best.values()]


def table_fields_for_item(item, chunks):
    item = str(item or "").strip()
    if not item:
        return {}
    for c in (chunks or {}).values():
        if c.get("chunk_type") != "table":
            continue
        rows = (c.get("table_ir") or {}).get("rows") or []
        for row in rows:
            cells = [str((x or {}).get("text") if isinstance(x, dict) else x or "").strip() for x in row]
            joined = " ".join(cells)
            if item not in joined:
                continue
            out = {}
            m = METHOD_RE.search(joined)
            if m:
                out["试验方法"] = m.group(0)
            for cell in cells:
                if not cell or cell == item:
                    continue
                if re.search(r"逐根|逐张|每批|每卷|每炉|每根", cell):
                    out.setdefault("取样数量", cell)
                    break
            if out.get("试验方法") and out.get("取样数量"):
                return out
            if out:
                best = dict(out)
    return best if 'best' in locals() else {}


def plan_contract(plan):
    errs = []
    orient = plan.get("orientation")
    if orient not in {"wide", "long", "transposed", "condition", "condition_rows", "matrix", "multi_block"}:
        errs.append("bad_orientation")
    dr = plan.get("data_rows") or {}
    try:
        f0, f1 = int(dr.get("from")), int(dr.get("to"))
        if f0 > f1:
            errs.append("bad_data_rows")
    except Exception:
        errs.append("bad_data_rows")
    roles = plan.get("column_roles") or []
    if not roles:
        errs.append("no_columns")
    if orient in ("wide", "condition", "condition_rows"):
        if not any(r.get("role") == "item" for r in roles):
            errs.append("wide_without_item")
    if orient == "transposed":
        if not any(r.get("role") == "item" for r in roles):
            errs.append("transposed_without_item")
        if not any(r.get("role") == "grade" for r in roles):
            errs.append("transposed_without_grade")
    if orient == "long" and not any(r.get("role") in ("value", "item") for r in roles):
        errs.append("long_without_value")
    return errs
MODEL_SLOTS = threading.BoundedSemaphore(6)


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


def call(system, user, max_tokens=8192):
    body = {"model": MODEL,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.0, "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False}}
    with MODEL_SLOTS:
        r = requests.post(API, json=body, timeout=900)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


def parse(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        pass
    start = text.find("{")
    if start < 0:
        return {}
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[start:])
        return obj
    except Exception:
        return {}


def grid_text(chunk):
    ir = chunk.get("table_ir") or {}
    lines = ["TABLE %s | %s" % (chunk.get("chunk_id"), chunk.get("title") or "")]
    for ri, row in enumerate((ir.get("rows") or [])[:80]):
        cells = []
        for ci, c in enumerate(row):
            txt = str(c.get("text") if isinstance(c, dict) else c or "").strip()
            if txt:
                cells.append("[R%d|C%d]%s" % (ri, ci, txt[:80]))
        if cells:
            lines.append(" ".join(cells))
    return "\n".join(lines)


def run_b1(prompt, category, vocab, doc_meta, batch):
    payload = {"category": category, "item_vocab": vocab, "document_meta": doc_meta,
               "tables": [{"table_id": c["chunk_id"], "caption": c.get("title") or "",
                           "grid_text": grid_text(c), "section_path": c.get("section_path") or "",
                           "clause_titles": []} for c in batch]}
    return parse(call(prompt, json.dumps(payload, ensure_ascii=False), max_tokens=8192))



def normalize_data_end(block, chunk):
    ir = chunk.get("table_ir") or {}
    grid = [[str((c or {}).get("text") if isinstance(c, dict) else c or "").strip() for c in row]
            for row in (ir.get("rows") or [])]
    data = dict(block.get("data_rows") or {})
    try:
        start = int(data.get("from"))
        end = int(data.get("to"))
    except Exception:
        return block
    while end >= start:
        vals = [v for v in grid[end] if v] if end < len(grid) else []
        if not vals:
            end -= 1
            continue
        if len(set(vals)) == 1 and (
                re.match(r"^[a-zA-Z]\s", vals[0]) or
                re.search(r"注[:：]|当需方|普通退火|等温退火|允许供方|不合格|表注", vals[0])):
            end -= 1
            continue
        break
    data["to"] = end
    block["data_rows"] = data
    return block


def normalize_data_start(block, chunk):
    """把“不大于/不小于/单位”资格行归入 header，修正 data_rows.from。"""
    ir = chunk.get("table_ir") or {}
    grid = [[str((c or {}).get("text") if isinstance(c, dict) else c or "").strip() for c in row]
            for row in (ir.get("rows") or [])]
    hr = [int(x) for x in (block.get("header_rows") or []) if str(x).isdigit()]
    data = block.get("data_rows") or {}
    try:
        start = int(data.get("from"))
        end = int(data.get("to"))
    except Exception:
        return block
    header_words = ("不大于", "不小于", "以下", "单位", "公称厚度")
    while start <= end and start < len(grid):
        vals = [v for v in grid[start] if v]
        if not vals:
            start += 1
            continue
        if all(any(w in v for w in header_words) for v in vals):
            if start not in hr:
                hr.append(start)
            start += 1
            continue
        # 重复表头行：首行多个单元格与前面表头完全相同，不能当数据
        header_vals = {v for r in hr if r < len(grid) for v in grid[r] if v}
        if start + 1 <= end and sum(1 for v in vals if v in header_vals) >= 2:
            if start not in hr:
                hr.append(start)
            start += 1
            continue
        break
    block = dict(block)
    block["header_rows"] = sorted(set(hr))
    block["data_rows"] = {"from": start, "to": end}
    return block


def fallback_table_plan_annex(category, c, vocab):
    rows = [[str((x or {}).get("text") if isinstance(x, dict) else x or "").strip() for x in row]
            for row in ((c.get("table_ir") or {}).get("rows") or [])]
    if not rows:
        return None
    allowed = category_item_vocab(category)
    header_rows = list(range(0, min(2, len(rows))))
    hlast = max(header_rows) if header_rows else -1
    if hlast < 0:
        return None
    item_groups = []
    item_cols = []
    for cno in range(1, max((len(r) for r in rows), default=0)):
        htext = " ".join(rows[h][cno] for h in header_rows if h < len(rows) and cno < len(rows[h]) and rows[h][cno])
        if not htext:
            continue
        norm = _norm_item(htext)
        matched = next((a for a in allowed if len(str(a)) >= 2 and a in norm), "")
        if not matched and "规定比例延伸" in htext:
            matched = next((a for a in allowed if "规定非比例延伸" in a), "规定比例延伸强度")
        if not matched and re.search(r"抗拉|强度|伸长|收缩|硬度|晶粒|冲击", htext):
            last = next((rows[h][cno] for h in reversed(header_rows)
                         if h < len(rows) and cno < len(rows[h]) and rows[h][cno]), "")
            matched = last or htext
        if not matched:
            continue
        name = matched or htext
        if len(str(name).strip()) < 2:
            name = htext
        unit = ""
        mu = re.search(r"/([^/\s]+)", htext)
        if mu:
            unit = mu.group(1)
        elif "%" in htext:
            unit = "%"
        item_cols.append(cno)
        item_groups.append({"name": name, "unit": unit, "value_operator": "≥", "condition_field": "",
                            "conditions": [], "cols": [cno]})
    if not item_groups:
        return None
    start = hlast + 1
    end = len(rows) - 1
    while end >= start:
        vals = [x for x in rows[end] if x]
        if not vals:
            end -= 1
            continue
        if len(set(vals)) == 1 and re.search(r"注[:：]|当需方|普通退火|等温退火|允许供方|不合格", vals[0]):
            end -= 1
            continue
        break
    if end < start:
        return None
    block = {"block_id": "b1", "header_rows": header_rows, "data_rows": {"from": start, "to": end},
             "row_axis": {"role": "grade", "col": 0, "name": "牌号", "unit": ""},
             "record_columns": item_cols, "value_mode": "single", "conditions": [], "column_attrs": [],
             "row_filter": {"logic": "all", "conditions": []},
             "row_keys": [{"col": 0, "role": "grade", "field": "材料牌号"}],
             "columns": [], "item_groups": item_groups, "footnote_markers": [],
             "strip_footnote_from": [], "notes": []}
    return {"table_id": c["chunk_id"], "table_role": "data", "orientation": "wide", "use": "primary",
            "blocks": [block], "unresolved": []}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True)
    ap.add_argument("--category", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--package", default="")
    ap.add_argument("--prompt-dir", default=str(ROOT / "route_b" / "prompts"))
    ap.add_argument("--batch-size", type=int, default=4)
    ap.add_argument("--plans-only", action="store_true", help="只生成正式 S5 计划，不执行 S6")
    ap.add_argument("--workers", type=int, default=6, help="类别内 B1 批次并发数")
    a = ap.parse_args()
    prompt_dir = pathlib.Path(a.prompt_dir)
    task_dir = ROOT / "pipeline/tasks" / a.task
    pkg_path = pathlib.Path(a.package) if a.package else (task_dir / "s4/ev/package.json")
    pkg = load(pkg_path)
    chunks = {c["chunk_id"]: c for c in load(task_dir / "index/structure/structure_chunks.json")["chunks"]}
    cat = next(c for c in pkg["categories"] if c["category"] == a.category)
    ev = [chunks[e.get("chunk_id")] for e in (cat.get("evidence") or []) if e.get("chunk_id") in chunks]
    tables = [c for c in ev if c.get("chunk_type") == "table"]
    clauses = [{"chunk_id": c["chunk_id"], "title": c.get("title") or "",
                "text": str(c.get("text") or "")[:3000]} for c in ev if c.get("chunk_type") != "table"]
    vocab = []
    for rule in cat.get("special_requirements") or []:
        if isinstance(rule, dict):
            vocab += [x for x in (rule.get("vocabulary") or []) if x not in vocab]
    doc_meta = pkg.get("common") or {}
    b1_prompt = (prompt_dir / "b1_table_plan_prompt.md").read_text(encoding="utf-8")

    batches = [tables[i:i + a.batch_size] for i in range(0, len(tables), a.batch_size)]
    b1_raw = []
    table_plans = []
    b1_gaps = []

    def _b1(batch):
        return run_b1(b1_prompt, a.category, vocab, doc_meta, batch)

    with ThreadPoolExecutor(max_workers=min(max(1, a.workers), max(1, len(batches)))) as ex:
        for obj in ex.map(_b1, batches):
            b1_raw.append(obj)
            table_plans.extend(obj.get("tables") or [])
            b1_gaps.extend(obj.get("gaps") or [])
    by_id = {str(x.get("table_id")): x for x in table_plans if isinstance(x, dict)}
    # 附录中的数据表：B1 没选时按表头补一个数据计划
    planned_primary = {str(x.get("table_id")) for x in table_plans
                       if isinstance(x, dict) and x.get("use") == "primary"}
    for c in tables:
        cid = c.get("chunk_id")
        title = str(c.get("title") or "")
        if not re.search(r"表\s*[A-Z]\.\d|附录", title + " " + str(c.get("section_path") or "")):
            continue
        if not re.search(r"室温|力学性能|化学成分|拉伸|强度", title + " " + str(c.get("section_path") or "")):
            continue
        fp = fallback_table_plan_annex(a.category, c, vocab)
        if not fp:
            continue
        existing = next((x for x in table_plans
                         if isinstance(x, dict) and str(x.get("table_id")) == str(cid)
                         and x.get("use") == "primary"), None)
        def _ngroups(plan):
            try:
                return len((plan.get("blocks") or [{}])[0].get("item_groups") or [])
            except Exception:
                return 0
        if existing and _ngroups(fp) > _ngroups(existing):
            table_plans = [x for x in table_plans if x is not existing]
            table_plans.append(fp)
            by_id[str(cid)] = fp
        elif not existing:
            table_plans.append(fp)
            by_id[str(cid)] = fp

    # B2
    support = []
    for p in table_plans:
        if str(p.get("table_role") or "") in ("inspection", "sampling", "method", "reference"):
            c = next((x for x in tables if x["chunk_id"] == p.get("table_id")), None)
            if c:
                block = (p.get("blocks") or [{}])[0]
                cols = []
                for x in (block.get("columns") or []):
                    cols.append({"col": x.get("col"), "role": x.get("role")})
                for x in (block.get("row_keys") or []):
                    cols.append({"col": x.get("col"), "role": x.get("role")})
                support.append({"table_id": c["chunk_id"], "columns": cols, "rows": grid_text(c).splitlines()[1:]})
    role_to_field = {"method": "试验方法", "sampling_quantity": "取样数量",
                     "sampling_position": "取样位置", "sampling_direction": "取样方向",
                     "sampling_note": "取样说明", "temperature": "试验温度"}
    for p in table_plans:
        if p.get("use") != "primary":
            continue
        block = (p.get("blocks") or [{}])[0]
        covered = set()
        for col in block.get("columns") or []:
            f = role_to_field.get(str(col.get("role") or ""))
            if f:
                covered.add(f)
        existing = {str(x.get("field") or "") for x in (p.get("unresolved") or [])}
        for f in SUPP_FIELDS:
            if f not in covered and f not in existing:
                p.setdefault("unresolved", []).append({
                    "field": f, "reason": "未直接绑定，按契约补全",
                    "hints": {"table_id": p.get("table_id")},
                })
    requests2 = []
    for p in table_plans:
        if p.get("use") != "primary":
            continue
        fields = list(dict.fromkeys(["材料牌号"] + [str(x.get("field") or "") for x in (p.get("unresolved") or [])
                                     if str(x.get("field") or "") in SUPP_FIELDS]))
        if fields:
            requests2.append({"table_id": p.get("table_id"), "project": a.category, "fields": fields})
    method_clauses = []
    refs = set()
    # 只从支持表行提取“见X.Y”，避免普通条款里的“见第1章”干扰
    for st in support:
        for line in st.get("rows") or []:
            for m in re.findall(r"见\s*(\d+(?:\.\d+)+)", str(line)):
                refs.add(m)
    if refs:
        candidates = []
        for c in chunks.values():
            if c.get("chunk_type") != "section":
                continue
            text = str(c.get("text") or "")
            title = str(c.get("title") or "")
            score = sum(1 for r in refs if r in title or r in text)
            if score:
                candidates.append((score, c.get("chunk_id"), title, text))
        candidates.sort(key=lambda x: -x[0])
        for score, cid, title, text in candidates[:12]:
            method_clauses.append({"chunk_id": cid, "title": title, "text": text[:4000]})
    b2_payload = {
        "category": a.category, "document_meta": doc_meta, "clauses": clauses,
        "method_clauses": method_clauses,
        "requests": requests2, "support_tables": support, "item_vocab": vocab,
    }
    b2_prompt = (prompt_dir / "b2_clause_supplement_prompt.md").read_text(encoding="utf-8")
    b2 = parse(call(b2_prompt, json.dumps(b2_payload, ensure_ascii=False), max_tokens=8192))

    # Compile table_plan_v2
    plans = []
    for p in table_plans:
        tid = str(p.get("table_id") or "")
        c = next((x for x in tables if x["chunk_id"] == tid), None)
        if not c or p.get("use") != "primary" or str(p.get("table_role")) != "data":
            continue
        field_rules = []
        support_ids = {str(x.get("table_id") or "") for x in support}
        for sup in b2.get("supplements") or []:
            stid = str(sup.get("table_id") or (sup.get("target") or {}).get("table_id") or "")
            # B2 有时把 table_id 写成支持表；只要目标类别包含该支持表也接受
            if stid != tid and stid not in support_ids:
                continue
            fields = {k: sanitize_supplement(k, v) for k, v in (sup.get("fields") or {}).items() if k in SUPP_FIELDS and str(v).strip()}
            fields = {k: v for k, v in fields.items() if v}
            if "持久" in a.category:
                pref = preferred_method(a.category, chunks)
                if pref:
                    fields["试验方法"] = pref
            if "试验方法" in fields:
                mv = resolve_method(fields["试验方法"], method_clauses, chunks, a.category)
                if mv:
                    fields["试验方法"] = mv
                else:
                    fields.pop("试验方法", None)
            if fields:
                field_rules.append({"match": [], "fields": fields, "mode": "fill_empty", "source": sup.get("source") or {}})
        auto_fields = auto_support_fields(a.category, support, chunks)
        existing_fields = set()
        for fr in field_rules:
            existing_fields.update((fr.get("fields") or {}).keys())
        auto_fields = {k: v for k, v in auto_fields.items() if k not in existing_fields}
        if auto_fields:
            field_rules.append({"match": [], "fields": auto_fields, "mode": "fill_empty", "source": {"via": "support_table_auto"}})
        if "持久" in a.category:
            pref = preferred_method(a.category, chunks)
            if pref:
                found = False
                for fr in field_rules:
                    if "试验方法" in (fr.get("fields") or {}):
                        fr["fields"]["试验方法"] = pref
                        found = True
                if not found:
                    field_rules.append({"match": [], "fields": {"试验方法": pref}, "mode": "fill_empty",
                                        "source": {"via": "category_preferred_method"}})
        fixed_temp = category_constraints(a.category).get("fixed_temperature")
        if fixed_temp:
            existing_fields = set()
            for fr in field_rules:
                existing_fields.update((fr.get("fields") or {}).keys())
            if "试验温度" not in existing_fields:
                field_rules.append({"match": [], "fields": {"试验温度": str(fixed_temp)}, "mode": "fill_empty",
                                    "source": {"via": "category_fixed_temperature"}})
        for bi, rawblock in enumerate(p.get("blocks") or [{}]):
            block = normalize_data_end(normalize_data_start(rawblock, c), c)
            roles = []
            for rk in block.get("row_keys") or []:
                if rk.get("col") is not None:
                    roles.append({"col": int(rk["col"]), "role": rk.get("role") or "unknown",
                                  "field": rk.get("field") or "", "header_path": [rk.get("field") or ""]})
            item_cols = set()
            for g in block.get("item_groups") or []:
                for x in g.get("cols") or []:
                    item_cols.add(int(x))
            grid = [[str((x or {}).get("text") if isinstance(x, dict) else x or "").strip() for x in row]
                    for row in ((c.get("table_ir") or {}).get("rows") or [])]
            hrows = [int(x) for x in (block.get("header_rows") or []) if str(x).isdigit()]
            for col in block.get("columns") or []:
                if col.get("col") is None:
                    continue
                cno = int(col["col"])
                hp = []
                for hr in hrows:
                    if hr < len(grid) and cno < len(grid[hr]) and grid[hr][cno]:
                        hp.append(grid[hr][cno])
                if col.get("role") == "item" and cno not in item_cols:
                    roles.append({"col": cno, "role": "item", "field": "标准要求",
                                  "item_name": col.get("field") or col.get("name") or "",
                                  "unit": col.get("unit") or "", "value_operator": "",
                                  "header_path": hp or [col.get("field") or col.get("name") or ""]})
                    item_cols.add(cno)
                elif col.get("role") != "item" and cno not in item_cols:
                    roles.append({"col": cno, "role": col.get("role") or "unknown",
                                  "field": col.get("field") or "", "header_path": hp or [col.get("field") or ""]})
            for g in block.get("item_groups") or []:
                cols = g.get("cols") or []
                conds = g.get("conditions") or ((g.get("condition") or {}).get("values") or [])
                cfield = g.get("condition_field") or (g.get("condition") or {}).get("field") or ""
                for i, col in enumerate(cols):
                    cond = conds[i] if i < len(conds) else ""
                    roles.append({"col": int(col), "role": "item", "field": "标准要求",
                                  "item_name": g.get("name") or "", "unit": g.get("unit") or "",
                                  "value_operator": g.get("value_operator") or g.get("operator") or "",
                                  "header_path": [g.get("name") or "", cond] if cond else [g.get("name") or ""],
                                  "condition": ({cfield: cond} if (cfield and cond) else {})})
            if "化学" in a.category:
                # B1 有时把 Ti 等主成分列当成非项目列；按表头和类别词表补回
                allowed_chem = category_item_vocab(a.category)
                used_cols = {r.get("col") for r in roles if isinstance(r.get("col"), int)}
                maxcols = max((len(r) for r in grid), default=0)
                for cno in range(1, maxcols):
                    if cno in used_cols:
                        continue
                    hp = [grid[h][cno] for h in hrows if h < len(grid) and cno < len(grid[h]) and grid[h][cno]]
                    label = hp[-1] if hp else ""
                    if not label:
                        continue
                    norm = _norm_item(label)
                    is_special = bool(re.search(r"(其余|其他).*(单个|单一)|(其余|其他).*总和", label))
                    is_elem = bool(re.fullmatch(r"[A-Z][a-z]?", label.strip())) or norm in allowed_chem
                    if not (is_special or is_elem):
                        continue
                    roles.append({"col": cno, "role": "item", "field": "标准要求",
                                  "item_name": label, "unit": "%", "value_operator": "≤",
                                  "header_path": [label], "condition": {}})
                    used_cols.add(cno)
            cons = category_constraints(a.category)
            excluded = cons.get("exclude_item_keywords") or []
            row_mode = cons.get("row_temperature_mode") or ""
            temp_filter = cons.get("temperature_filter") or ""
            rf = block.get("row_filter") or {}
            if not (rf.get("conditions") or []):
                try:
                    d0 = int((block.get("data_rows") or {}).get("from"))
                    d1 = int((block.get("data_rows") or {}).get("to"))
                except Exception:
                    d0, d1 = 1, len(grid) - 1
                temp_col = None
                for cno in range(0, max((len(r) for r in grid), default=0)):
                    htxt = " ".join(grid[h][cno] for h in hrows
                                    if h < len(grid) and cno < len(grid[h]) and grid[h][cno])
                    if re.search(r"试验温度|温度|temperature", htxt, re.I):
                        temp_col = cno
                        break
                if temp_col is not None:
                    vals = []
                    for r in range(d0, min(d1, len(grid) - 1) + 1):
                        if temp_col < len(grid[r]) and grid[r][temp_col]:
                            vals.append((r, grid[r][temp_col]))
                    distinct = list(dict.fromkeys(v for _, v in vals if str(v).strip()))

                    def _is_low(v):
                        if re.search(r"低温|零下|负", str(v)):
                            return True
                        m = re.search(r"-?\d+", str(v))
                        return bool(m and int(m.group()) < 10)

                    temp_conds = block.get("conditions") or []
                    if not any(isinstance(cc, dict) and cc.get("col") == temp_col for cc in temp_conds):
                        temp_conds.append({"col": temp_col, "label": "试验温度"})
                    if temp_filter == "low":
                        low_vals = [v for _, v in vals if _is_low(v)]
                        if low_vals and len(low_vals) < len(vals):
                            block["row_filter"] = {"logic": "all", "conditions": [
                                {"col": temp_col, "op": "in", "values": list(dict.fromkeys(low_vals))}]}
                            block["conditions"] = temp_conds
                            for role in roles:
                                if role.get("role") == "item":
                                    role["condition"] = {}
                    elif row_mode == "room":
                        picked = next((v for _, v in vals if re.search(r"室温|常温|ambient|RT", v, re.I)), "")
                        if picked:
                            block["row_filter"] = {"logic": "all", "conditions": [
                                {"col": temp_col, "op": "eq", "value": picked}]}
                            block["row_axis"] = {"role": "condition", "col": temp_col, "name": "试验温度", "unit": ""}
                    elif row_mode == "high" or len(distinct) >= 2:
                        # 通用规则：一个表里存在多个温度值时，保留全部温度行
                        block["conditions"] = temp_conds
                        for role in roles:
                            if role.get("role") == "item":
                                role["condition"] = {}

            if excluded:
                def _bad_item(r):
                    if r.get("role") != "item":
                        return False
                    text = str(r.get("item_name") or "") + " " + " ".join(r.get("header_path") or [])
                    return any(k in text for k in excluded)
                roles = [r for r in roles if not _bad_item(r)]
            if cons.get("strict_item_vocab"):
                allowed = category_item_vocab(a.category)
                if allowed:
                    def _allowed_item(r):
                        if r.get("role") != "item":
                            return True
                        raw_text = str(r.get("item_name") or "") + " " + " ".join(str(x) for x in (r.get("header_path") or []))
                        text = _norm_item(raw_text)
                        tokens = {x.lower() for x in re.findall(r"[A-Za-z]{1,8}|[\u4e00-\u9fff]{2,}", raw_text)}
                        if cons.get("allow_item_keywords") and any(k in text for k in cons["allow_item_keywords"]):
                            return True
                        for a in allowed:
                            a = str(a or "").strip().lower()
                            if not a:
                                continue
                            if len(a) == 1:
                                if a in tokens:
                                    return True
                            elif a in text or any(a in tok for tok in tokens):
                                return True
                        # 化学分析中的“其他元素（单个/总和）”列
                        if ("其他" in text or "其余" in text) and any(k in text for k in ("单个", "总和", "合计", "总量")):
                            return True
                        return False
                    roles = [r for r in roles if _allowed_item(r)]
            try:
                dstart = int((block.get("data_rows") or {}).get("from"))
            except Exception:
                dstart = 1
            # 表头限定词 → value_operator；条件列做语义校验
            item_roles = [r for r in roles if r.get("role") == "item"]
            for role in item_roles:
                cno = role.get("col")
                if not isinstance(cno, int):
                    continue
                texts = []
                for rr in range(0, min(dstart + 1, len(grid))):
                    if cno < len(grid[rr]) and grid[rr][cno]:
                        texts.append(grid[rr][cno])
                htext = " ".join(texts)
                if not role.get("value_operator"):
                    if re.search(r"不大于|≤|<=|\ble\b", htext, re.I):
                        role["value_operator"] = "≤"
                    elif re.search(r"不小于|≥|>=|\bge\b", htext, re.I):
                        role["value_operator"] = "≥"
                if not role.get("value_operator") and cons.get("bare_value_operator"):
                    role["value_operator"] = str(cons.get("bare_value_operator"))
            if cons.get("column_header_temperature"):
                for role in item_roles:
                    hp = [str(x) for x in (role.get("header_path") or []) if str(x).strip()]
                    if not hp:
                        continue
                    last = hp[-1].strip()
                    mtemp = re.fullmatch(r"(-?\d{1,4}(?:\.\d+)?)(?:\s*[°℃]\s*C?)?", last)
                    if mtemp:
                        cond = dict(role.get("condition") or {})
                        cond.setdefault("试验温度", last)
                        role["condition"] = cond
            raw_conditions = block.get("conditions") or [
                {"col": r["col"], "label": r.get("field") or r.get("name") or ""}
                for r in roles if r.get("role") in ("condition", "temperature", "dimension", "direction")
            ]
            valid_conditions = []
            item_words = r"冲击|硬度|抗拉|强度|延伸|伸长|收缩|弯曲|蠕变|持久|吸收能量"
            for cc in raw_conditions:
                cno = cc.get("col")
                label = str(cc.get("label") or "")
                if not isinstance(cno, int):
                    continue
                texts = []
                for rr in range(0, min(dstart + 1, len(grid))):
                    if cno < len(grid[rr]) and grid[rr][cno]:
                        texts.append(grid[rr][cno])
                htext = " ".join(texts)
                if re.search(r"温度|temperature", label, re.I):
                    if re.search(item_words, htext, re.I) or not re.search(r"温度|temperature|°C|℃", htext, re.I):
                        continue
                elif re.search(r"方向|direction", label, re.I):
                    if not re.search(r"纵向|横向|轴向|径向|弦向", htext):
                        continue
                elif re.search(r"厚度|直径|尺寸|规格|dimension|size", label, re.I):
                    if not re.search(r"厚度|直径|尺寸|规格|截面|外径|内径|壁厚|size|thickness|diameter", htext, re.I):
                        continue
                elif re.search(item_words, htext, re.I):
                    continue
                valid_conditions.append(cc)
            block["conditions"] = valid_conditions
            rf = block.get("row_filter") or {}
            kept_rf = []
            for cc in rf.get("conditions") or []:
                cno = cc.get("col")
                if not isinstance(cno, int):
                    continue
                texts = []
                for rr in range(0, min(dstart + 1, len(grid))):
                    if cno < len(grid[rr]) and grid[rr][cno]:
                        texts.append(grid[rr][cno])
                htext = " ".join(texts)
                if re.search(item_words, htext, re.I):
                    continue
                kept_rf.append(cc)
            block["row_filter"] = {"logic": rf.get("logic") or "all", "conditions": kept_rf}
            orientation = "wide" if p.get("orientation") == "multi_block" else (p.get("orientation") or "wide")
            if orientation in ("wide", "condition", "condition_rows") and not item_roles:
                continue
            if orientation == "transposed" and (not item_roles or not any(r.get("role") == "grade" for r in roles)):
                continue
            if orientation == "long" and not any(r.get("role") in ("value", "item") for r in roles):
                continue
            for role in roles:
                if role.get("role") != "item":
                    continue
                cno = role.get("col")
                if not isinstance(cno, int):
                    continue
                for hr in hrows:
                    if hr < len(grid) and cno < len(grid[hr]):
                        val = str(grid[hr][cno] or "")
                        if "纵向" in val or "横向" in val or "轴向" in val:
                            role["direction"] = "横向" if "横向" in val else ("纵向" if "纵向" in val else "轴向")
            # 通用行轴兜底：未输出的首列行标签/状态/牌号列
            has_axis = any(r.get("role") in ("grade", "status", "condition") for r in roles)
            if not has_axis and str(p.get("orientation") or "wide") in ("wide", "condition", "condition_rows"):
                item_cols = {r.get("col") for r in roles if r.get("role") == "item"}
                try:
                    d0 = int((block.get("data_rows") or {}).get("from"))
                    d1 = int((block.get("data_rows") or {}).get("to"))
                except Exception:
                    d0, d1 = 1, len(grid) - 1
                for cno in range(0, max((len(r) for r in grid), default=0)):
                    if cno in item_cols:
                        continue
                    header = " ".join(grid[h][cno] for h in hrows
                                      if h < len(grid) and cno < len(grid[h]) and grid[h][cno])
                    if not header:
                        continue
                    if re.search(r"类型|状态|等级|级别|牌号|钢级|类别|type|status|grade|class|level", header, re.I):
                        vals = [grid[r][cno] for r in range(d0, min(d1, len(grid) - 1) + 1)
                                if cno < len(grid[r]) and grid[r][cno]]
                        if vals:
                            role = "grade" if re.search(r"牌号|钢级|grade", header, re.I) else "status"
                            roles.append({"col": cno, "role": role, "field": "",
                                          "header_path": [header]})
                            block["row_axis"] = {"role": role, "col": cno, "name": header, "unit": ""}
                            break
            table_title = str(c.get("title") or "")
            if re.search(r"删除的|废止的|作废的|已删除", table_title):
                continue
            plans.append({"plan_id": "P_%s_b%d" % (tid, bi + 1), "category": a.category, "source_type": "table_plan_v2", "chunk_id": tid,
                          "table_role": p.get("table_role") or "data",
                          "orientation": "wide" if p.get("orientation") == "multi_block" else (p.get("orientation") or "wide"),
                          "header_rows": block.get("header_rows") or [0], "data_rows": block.get("data_rows") or {},
                          "row_filter": block.get("row_filter") or {"logic": "all", "conditions": []},
                          "row_axis": block.get("row_axis") or {},
                          "record_columns": block.get("record_columns") or [r["col"] for r in roles if r.get("role") in ("item", "value")],
                          "value_mode": block.get("value_mode") or "single",
                          "conditions": block.get("conditions") or [{"col": r["col"], "label": r.get("field") or r.get("name") or ""} for r in roles if r.get("role") in ("condition", "temperature", "dimension", "direction")],
                          "column_attrs": block.get("column_attrs") or [{"col": r["col"], "attr_kind": r.get("role"), "attr_value": r.get("condition") or ""} for r in roles if r.get("condition")],
                          "default_unit": (re.search(r"(WT%|ppm|MPa|GPa|%|mm|级|J|HBW|HRC|HV)", str(c.get("title") or "")).group(1) if re.search(r"(WT%|ppm|MPa|GPa|%|mm|级|J|HBW|HRC|HV)", str(c.get("title") or "")) else ""),
                          "item_col": next((int(r["col"]) for r in roles if r.get("role") == "item"), 0),
                          "blocks": [{"block_id": block.get("block_id") or ("b%d" % (bi + 1)),
                                      "header_rows": block.get("header_rows") or [],
                                      "data_rows": block.get("data_rows") or {},
                                      "column_roles": roles}],
                          "column_roles": roles,
                          "footnote_markers": block.get("footnote_markers") or [],
                          "strip_footnote_from": block.get("strip_footnote_from") or [],
                          "field_rules": field_rules, "records": [], "gaps": [],
                          "contract_errors": []})
            plan_obj = plans[-1]
            plan_obj["contract_errors"] = plan_contract(plan_obj)

    # NDT：行=检测方法，列=区域/检查方，矩阵重建
    if any(k in a.category for k in ("无损检测", "探伤")):
        for pl in plans:
            if pl.get("source_type") != "table_plan_v2":
                continue
            if pl.get("orientation") not in ("wide", "condition", "condition_rows"):
                continue
            c = next((x for x in tables if x["chunk_id"] == pl.get("chunk_id")), None)
            if not c:
                continue
            grid = [[str((x or {}).get("text") if isinstance(x, dict) else x or "").strip() for x in row]
                    for row in ((c.get("table_ir") or {}).get("rows") or [])]
            hrows = [int(x) for x in (pl.get("header_rows") or []) if str(x).isdigit()]
            roles = []
            for cno in range(1, max((len(r) for r in grid), default=0)):
                hp = [grid[h][cno] for h in hrows if h < len(grid) and cno < len(grid[h]) and grid[h][cno]]
                if not hp:
                    continue
                region = next((x for x in hp if re.fullmatch(r"[IVX]+", x)), "")
                party = next((x for x in hp if x in ("F", "R")), "")
                label = ("区域" + region if region else "") + ("-" + party if party else "")
                roles.append({"col": cno, "role": "value",
                              "item_name": label or "-".join(dict.fromkeys(hp)),
                              "header_path": hp, "unit": ""})
            pl["orientation"] = "matrix"
            pl["row_axis"] = {"role": "item", "col": 0, "name": "检测项目", "unit": ""}
            pl["column_roles"] = roles
            pl["record_columns"] = [r["col"] for r in roles]
            pl["contract_errors"] = []
    dedup = {}
    for pl in plans:
        dedup.setdefault(str(pl.get("plan_id") or ""), pl)
    plans = list(dedup.values())

    # clause plans
    recs = []
    conditional = 0
    has_table_data = any(pl.get("source_type") == "table_plan_v2" for pl in plans)
    for cr in b2.get("clause_records") or []:
        if has_table_data:
            continue
        row = {f: "" for f in FIELDS}
        req_text = str(cr.get("标准要求") or "").strip()
        # 判定/复检规则不是验收要求
        if req_text in ("合格", "不合格") or re.search(r"判该批|允许供方|检验结果.*不合格|不合格时", req_text):
            continue
        # “符合表X/按表X规定”是引用，不是独立验收值
        if re.match(r"^(符合|按|见)\s*表", req_text):
            continue
        row["项目名称"] = str(cr.get("项目名称") or "")
        row["标准要求"] = req_text
        row["单位"] = str(cr.get("单位") or "")
        quote_text = str(cr.get("quote") or "") + " " + req_text
        if re.search(r"探伤|检测|试验|检验", quote_text):
            mstd = METHOD_RE.search(quote_text)
            if mstd:
                row["试验方法"] = mstd.group(0)
        if "逐根" in quote_text:
            row["取样数量"] = "逐根"
        if not row.get("试验方法") or not row.get("取样数量"):
            tf = table_fields_for_item(row.get("项目名称"), chunks)
            for k, v in tf.items():
                if not row.get(k):
                    row[k] = v
        if str(cr.get("record_type") or "requirement") == "conditional":
            conditional += 1
        recs.append(row)
    if "探伤" in a.category:
        ndt_recs = parse_ndt_clauses(chunks)
        if ndt_recs:
            recs = ndt_recs
            for row in recs:
                tf = table_fields_for_item(row.get("项目名称"), chunks)
                for k, v in tf.items():
                    if not row.get(k):
                        row[k] = v
    if recs:
        def _sup_context(sup):
            src = sup.get("source") or {}
            cid = str(src.get("chunk_id") or "")
            parts = [str(src.get("quote") or "")]
            c = chunks.get(cid) or {}
            parts.append(str(c.get("title") or ""))
            rows = (c.get("table_ir") or {}).get("rows") or []
            try:
                ri = int(src.get("row"))
            except Exception:
                ri = -1
            if 0 <= ri < len(rows):
                parts.append(" ".join(str((x or {}).get("text") if isinstance(x, dict) else x or "") for x in rows[ri]))
            return " ".join(parts)

        supp_items = []
        clause_fields = {}
        for sup in b2.get("supplements") or []:
            fields = {}
            for k, v in (sup.get("fields") or {}).items():
                if k not in SUPP_FIELDS:
                    continue
                sv = sanitize_supplement(k, v)
                if k == "试验方法":
                    sv = resolve_method(sv, method_clauses, chunks, a.category)
                if sv:
                    fields[k] = sv
                    clause_fields.setdefault(k, sv)
            supp_items.append((_sup_context(sup), fields))
        for k, v in auto_support_fields(a.category, support, chunks).items():
            clause_fields.setdefault(k, v)
        for row in recs:
            item = str(row.get("项目名称") or "")
            best_fields = {}
            best_score = 0
            for text, fields in supp_items:
                score = 0
                if item and item in text:
                    score += 10
                else:
                    toks = [x for x in re.findall(r"[\u4e00-\u9fff]{2,}", item) if x]
                    score += sum(1 for x in toks if x in text)
                if score > best_score:
                    best_score = score
                    best_fields = fields
            apply_fields = dict(clause_fields)
            apply_fields.update(best_fields)
            for k, v in apply_fields.items():
                if not row.get(k):
                    row[k] = v
        plans.append({"plan_id": "P_B2_CLAUSE", "source_type": "clause_plan", "records": recs, "gaps": []})

    outdir = pathlib.Path(a.out)
    plan_dir = outdir / "plans"
    catdir = plan_dir / re.sub(r'[\\/:*?"<>|\s]+', "_", a.category)
    catdir.mkdir(parents=True, exist_ok=True)
    (catdir / "plan.json").write_text(json.dumps({"category": a.category, "plans": plans},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")
    (outdir / "route_b.json").write_text(json.dumps({"b1": b1_raw, "b2": b2}, ensure_ascii=False, indent=1), encoding="utf-8")
    (outdir / "b2_payload.json").write_text(json.dumps(b2_payload, ensure_ascii=False, indent=1), encoding="utf-8")
    if not a.plans_only:
        subprocess.run([sys.executable, str(ROOT / "pipeline/steps/s6_execute_chunks_v1.py"),
                        "--plans-dir", str(plan_dir),
                        "--chunks", str(task_dir / "index/structure/structure_chunks.json"),
                        "--out", str(outdir / "records"),
                        "--categories", str(task_dir / "s3/categories.json")], check=False)
    print(json.dumps({"category": a.category, "b1_calls": len(batches), "b2_calls": 1,
                      "tables": len(table_plans), "plans": len(plans),
                      "clause_records": len(recs), "conditional": conditional}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
