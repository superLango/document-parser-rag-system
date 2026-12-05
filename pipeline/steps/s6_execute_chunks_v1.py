#!/usr/bin/env python3
"""S6 executor for chunk-index S5 plans (table_plan / clause_plan / table_summary)."""
import argparse
import json
import pathlib
import re
from html.parser import HTMLParser

FIELDS = ["材料牌号", "项目名称", "标准要求", "单位", "试验方法", "尺寸厚度",
          "试样状态", "取样位置", "取样方向", "试验温度", "取样数量", "取样说明"]
METHOD_RE = re.compile(r"((?:GB\s*/?\s*T?|GJB|HB|ASTM|AMS|ISO|EN|DIN|JIS|Q/S|NB\s*/?\s*T?)\s*[A-Z]*\s*\d+(?:\.\d+)*(?:\s*-\s*\d+(?:\s*-\s*\d+)?)?(?:\s*:\s*\d{4})?)")


class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            a = dict(attrs)
            self.cell = {"text": "", "colspan": int(a.get("colspan") or 1),
                         "rowspan": int(a.get("rowspan") or 1)}
        elif tag == "br" and self.cell is not None:
            self.text.append(" ")

    def handle_data(self, data):
        if self.cell is not None:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.cell["text"] = re.sub(r"\s+", " ", "".join(self.text)).strip()
            self.text = []
            self.row.append(self.cell)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def html_grid(html):
    p = TableParser()
    p.feed(str(html or ""))
    raw_rows = p.rows
    grid, pending, maxcols = [], {}, 0
    for row in raw_rows:
        out, col = [], 0

        def fill_pending():
            nonlocal col
            while col in pending:
                text, rem = pending[col]
                out.append(text)
                if rem <= 1:
                    del pending[col]
                else:
                    pending[col] = (text, rem - 1)
                col += 1

        for cell in row:
            fill_pending()
            for _ in range(max(1, cell["colspan"])):
                out.append(cell["text"])
                if cell["rowspan"] > 1:
                    pending[col] = (cell["text"], cell["rowspan"] - 1)
                col += 1
        fill_pending()
        grid.append(out)
        maxcols = max(maxcols, len(out))
    for r in grid:
        r += [""] * (maxcols - len(r))
    return grid


def clean(v):
    s = str(v or "")
    s = (s.replace("\\geqslant", "≥").replace("\\leqslant", "≤")
          .replace("\\geq", "≥").replace("\\leq", "≤")
          .replace("\\times", "×").replace("\\pm", "±"))
    s = re.sub(r"\s+", " ", s).strip()
    if s in ("待补充", "待定", "待确认"):
        return ""
    return s


HEADER_ALIASES = {
    "取样数量": ["取样数量,个", "数量"],
    "取样位置": ["取样部位", "部位"],
    "取样方向": ["方向"],
    "试验方法": ["检验方法", "方法标准", "方法"],
}



def _sanitize_value(v):
    text = clean(v)
    if text.lower() in ("gaps", "not_applicable", "unknown", "n/a"):
        return ""
    text = (text.replace("\\leqslant", "≤").replace("\\geqslant", "≥")
                .replace("\\leq", "≤").replace("\\geq", "≥"))
    return text


def _apply_header_operator(value, path):
    value = clean(value)
    path = str(path or "").lower()
    if not value or value.lower() in ("gaps", "not_applicable", "unknown", "n/a"):
        return ""
    m = __import__("re").match(r"(?i)^(min|max)\s*([0-9.]+)$", value)
    if m:
        return ("≥" if m.group(1).lower() == "min" else "≤") + m.group(2)
    if value[0] in "≤≥<>~" or "~" in value or value.startswith("-"):
        return value
    # Do not treat a numeric range as a single min/max requirement.
    if __import__("re").search(r"[0-9]\s*[-~]\s*[0-9]", value):
        return value
    # 条件层里的“≤16”“>16~40”是尺寸/温度条件，不是要求值操作符。
    path_no_cond = __import__("re").sub(
        r"(?:≤|≥|\\leqslant|\\geqslant|<=|>=|>|<)\s*\d+(?:\s*[~-]\s*\d+)?", " ", path)
    if any(x in path_no_cond for x in ("≤", "\\leqslant", "\\leq", "<=", " max", "max,", "最大值")):
        return "≤" + value
    if any(x in path_no_cond for x in ("≥", "\\geqslant", "\\geq", ">=", " min", "min,", "最小值")):
        return "≥" + value
    return value


def _apply_item_conditions(rec, item, path_text):
    """从 item.header_path 提取尺寸/方向/温度/状态条件；不推断值。"""
    path = str(path_text or "")
    parts = [x.strip() for x in (item.get("header_path") or []) if str(x).strip()]
    if not parts:
        parts = [x for x in path.replace("/", " ").split() if x]
    numeric = [x for x in parts if __import__("re").search(r"\d", x) and "厚度" not in x and "直径" not in x]
    if any(x in path for x in ("厚度", "直径", "规格")) and numeric:
        rec["尺寸厚度"] = clean(numeric[-1])
    if any(x in path for x in ("状态", "交货状态", "热处理")) and not rec.get("试样状态"):
        cand = [x for x in parts if any(k in x for k in ("状态", "正火", "回火", "淬火", "轧制"))]
        if cand:
            rec["试样状态"] = clean(cand[-1])
    if any(x in path for x in ("方向", "纵向", "横向")) and not rec.get("取样方向"):
        cand = [x for x in parts if any(k in x for k in ("方向", "纵向", "横向", "轴向"))]
        if cand:
            rec["取样方向"] = clean(cand[-1])
    if "温度" in path and not rec.get("试验温度") and numeric:
        rec["试验温度"] = clean(numeric[-1])


def _method_numbers(value):
    """Keep only explicit method standard numbers; no number -> blank."""
    text = clean(value)
    if not text:
        return ""
    hits = METHOD_RE.findall(text)
    out = []
    for h in hits:
        h = clean(h)
        if h and h not in out:
            out.append(h)
    return "、".join(out)

def header_col(grid, header_rows, name):
    names = [name] + HEADER_ALIASES.get(name, [])
    for c in range(max((len(r) for r in grid), default=0)):
        for r in header_rows:
            if 0 <= r < len(grid) and c < len(grid[r]):
                cell = clean(grid[r][c])
                if any(n in cell for n in names):
                    return c
    return -1


def resolve_source(src, rec, grid, row, row_idx, header_rows, chunks, default_col=None):
    if not isinstance(src, dict):
        return ""
    st = str(src.get("source_type") or "")
    if src.get("value") not in (None, "") and (st not in ("table_cell", "column_condition") or src.get("mode") == "constant"):
        return clean(src.get("value"))
    if st in ("table_cell", "row_condition", "column_condition"):
        try:
            col = int(src.get("col"))
        except Exception:
            col = int(default_col) if default_col is not None else -1
        if 0 <= row_idx < len(grid) and 0 <= col < len(grid[row_idx]):
            return clean(grid[row_idx][col])
        return ""
    cid = str(src.get("chunk_id") or src.get("table_chunk_id") or "")
    c = chunks.get(cid) or {}
    if st in ("inspection_table", "sampling_table", "method_table") and c.get("html"):
        sg = html_grid(c["html"])
        sh = src.get("header_rows") or [0]
        if not isinstance(sh, list):
            sh = [0]
        key_name = str(src.get("lookup_key") or "检验项目")
        target = str(src.get("target") or "项目名称")
        value = rec.get(target) or rec.get("项目名称") or ""
        key_col = header_col(sg, sh, key_name)
        if key_col < 0:
            return ""
        for sr in sg[max(sh) + 1:]:
            if key_col < len(sr) and clean(sr[key_col]) == clean(value):
                # use field name from source or field key; caller handles
                return "__ROW_FOUND__"
        return ""
    text = str(c.get("text") or "")
    if st in ("method_clause", "method_table", "chapter_ref"):
        m = METHOD_RE.search(text)
        return m.group(1) if m else ""
    if st in ("clause", "sampling_clause", "requirement_clause", "document_meta", "common_evidence"):
        return src.get("value") or ""
    return ""


def _apply_extract(raw, spec):
    raw = clean(raw)
    if not spec:
        return raw
    mode = spec.get("mode")
    if mode == "split":
        parts = [clean(x) for x in re.split("|".join(re.escape(d) for d in (spec.get("delimiter") or [","])), raw)]
        try:
            idx = int(spec.get("part") or 0)
            return parts[idx] if 0 <= idx < len(parts) else raw
        except Exception:
            return raw
    if mode == "direction":
        for term in spec.get("terms") or []:
            if term in raw:
                return term
        return ""
    if mode == "rest":
        out = raw
        for term in spec.get("terms") or []:
            out = out.replace(term, "")
        return re.sub(r"^[,\s，]+|[,\s，]+$", "", out).strip()
    return raw


def supplement_lookup(field, src, rec, chunks, category=""):
    cid = str(src.get("chunk_id") or src.get("table_chunk_id") or "")
    c = chunks.get(cid) or {}
    if not c.get("html"):
        return ""
    sg = html_grid(c["html"])
    ir = c.get("table_ir") or {}
    hn = ir.get("header_rows") or 1
    sh = src.get("header_rows") or list(range(int(hn))) or [0]
    if not isinstance(sh, list):
        sh = [sh]
    key_name = str(src.get("lookup_key") or "检验项目")
    target = str(src.get("target") or "")
    lookup_value = str(src.get("lookup_value") or category or "")
    if not lookup_value and target:
        lookup_value = rec.get(target) or rec.get("项目名称") or ""
    key_col = header_col(sg, sh, key_name)
    fm = (src.get("field_map") or {}).get(field) or {}
    if isinstance(fm.get("col"), int):
        val_col = int(fm["col"])
    else:
        header_name = str(fm.get("header") or "")
        val_col = header_col(sg, sh, header_name) if header_name else header_col(sg, sh, field)
    if key_col < 0 or val_col < 0:
        return ""
    want = clean(lookup_value)
    for sr in sg[max(sh) + 1:]:
        if key_col >= len(sr):
            continue
        key = clean(sr[key_col])
        if not key:
            continue
        # exact, contains, or shared semantic suffix (布氏硬度 vs 室温硬度,
        # 高温光滑持久 vs 高温持久)
        if category_matches(want, key):
            val = clean(sr[val_col]) if val_col < len(sr) else ""
            if field == "试验方法" and re.fullmatch(r"\d+(?:\.\d+)*", val):
                return ""
            return _apply_extract(val, fm.get("extract"))
    return ""


CATEGORY_ALIASES = {
    "无损检测": ["超声波", "超声", "探伤"],
    "探伤": ["超声波", "超声", "无损检测"],
}


def looks_inspection_rows(grid):
    """Headerless continuation of an inspection table: item | timing | qty | method."""
    hits = 0
    for row in grid or []:
        text = " ".join(clean(x) for x in row)
        if METHOD_RE.search(text) and any(
                x in text for x in ("取样", "个/", "逐根", "按需", "每炉", "批", "交货状态")):
            hits += 1
    return hits >= 2


def category_matches(want, key):
    want, key = clean(want), clean(key)
    if not want or not key:
        return False
    if want == key or want in key or key in want:
        return True
    if want[-2:] and (want[-2:] in key or key[-2:] in want):
        return True
    grams = [want[i:i+2] for i in range(max(0, len(want) - 1))]
    if any(g and g in key for g in grams):
        return True
    for alias in CATEGORY_ALIASES.get(want, []):
        if alias in key or key in alias:
            return True
    return False


def element_matrix_records(grid):
    """Handle horizontal chemical tables: 元素/C/Cr... + 含量,%/0.05~..."""
    rows = []
    elem = re.compile(r"^[A-Z][a-z]?$")
    for i in range(len(grid) - 1):
        head, val = grid[i], grid[i + 1]
        # Pattern A: 元素 / C / Cr ...  +  含量,% / 0.05~...
        if any("元素" in clean(x) for x in head) and any("含量" in clean(x) for x in val):
            start = 0
        else:
            # Pattern B: 牌号 / Ni / Cr ... + UNS N06617 / ≥44.5 / ...
            symbols = [c for c in range(1, len(head)) if elem.match(clean(head[c]))]
            values = [c for c in range(1, len(val)) if any(x in clean(val[c]) for x in ("≤", "≥", "~", "%")) or re.match(r"^[0-9.]", clean(val[c]))]
            if len(symbols) < 3 or len(values) < 3:
                continue
            start = 1
        for c in range(start, max(len(head), len(val))):
            name = clean(head[c]) if c < len(head) else ""
            value = clean(val[c]) if c < len(val) else ""
            if not name or not value:
                continue
            if name in ("元素", "含量", "含量,%", "含量，%", "牌号", "化学成分"):
                continue
            if value in ("元素", "含量", "含量,%", "含量，%", "牌号", "化学成分"):
                continue
            if not (elem.match(name) or name in ("C", "Ni", "Cr", "Co", "Mo", "Fe", "Mn", "Al", "Cu", "Si", "P", "S", "Ti", "B", "La", "W")):
                continue
            rec = {f: "" for f in FIELDS}
            rec["项目名称"] = name
            rec["标准要求"] = value
            rec["单位"] = "%"
            rows.append(rec)
    return rows


def apply_supplements(records, supplements, chunks, category=""):
    for rec in records:
        for sup in supplements or []:
            sid = str(sup.get("chunk_id") or sup.get("table_chunk_id") or sup.get("block_id") or "")
            if not sid:
                continue
            src = dict(sup)
            src["chunk_id"] = sid
            for f in src.get("fields") or []:
                if f in FIELDS and not rec.get(f):
                    v = supplement_lookup(f, src, rec, chunks, category)
                    if v:
                        rec[f] = v
    return records



def _is_temperature_header(text):
    text = str(text or "").lower()
    return any(x in text for x in ("温度", "temperature", "t°c", "°c", "℃", "elevated", "@rt", "室温", "高温", "低温"))


def _fill_context_fields(rec, row, ir):
    """Preserve dimension/condition columns that are not the acceptance item."""
    paths = ir.get("header_paths") or []
    mapping = [
        (("厚度", "公称厚度", "尺寸", "规格", "thickness"), "尺寸厚度"),
        (("级别", "等级", "class", "level"), "级别"),
        (("区域", "area", "部位"), "区域"),
        (("检查方", "检验方", "inspector", "supplier"), "检查方"),
        (("牌号", "材料", "grade", "material"), "材料牌号"),
        (("锻件分类", "分类", "类别", "类型", "对象"), "分类"),
    ]
    for col, path in enumerate(paths):
        text = " ".join(path) if isinstance(path, (list, tuple)) else str(path)
        if not text or col >= len(row):
            continue
        for terms, field in mapping:
            if field and not rec.get(field) and any(term.lower() in text.lower() for term in terms):
                rec[field] = clean(row[col])
                break


def _clear_invalid_temperature(rec, field_sources, ir):
    src = (field_sources or {}).get("试验温度")
    if not isinstance(src, dict):
        return
    st = str(src.get("source_type") or "")
    if st not in ("table_cell", "row_condition", "column_condition"):
        return
    try:
        col = int(src.get("col"))
    except Exception:
        return
    paths = ir.get("header_paths") or []
    path = " ".join(paths[col]) if 0 <= col < len(paths) else ""
    if path and not _is_temperature_header(path):
        rec["试验温度"] = ""
    # A temperature equal to the acceptance value is almost always a column shift
    # (impact energy was read as temperature).
    temp = clean(rec.get("试验温度"))
    req = clean(rec.get("标准要求"))
    if temp and re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", temp):
        nums = re.findall(r"[0-9]+(?:\.[0-9]+)?", req)
        if temp in nums:
            rec["试验温度"] = ""


SAMPLING_RULE_FIELDS = {"取样数量", "取样位置", "取样方向", "取样说明"}


def _tokens(value):
    return [clean(x) for x in re.split(r"[,，、;；/]", str(value or "")) if clean(x)]


def _interval(value):
    """Parse a dimension/temperature expression into an inclusive numeric interval."""
    text = clean(value)
    nums = [float(x) for x in re.findall(r"-?[0-9]+(?:\.[0-9]+)?", text)]
    if not nums:
        return None, None
    if len(nums) >= 2:
        return min(nums[0], nums[1]), max(nums[0], nums[1])
    n = nums[0]
    if text.startswith(("≤", "<=", "小于", "不大于", "≤")):
        return float("-inf"), n
    if text.startswith(("<", "小于")):
        return float("-inf"), n
    if text.startswith(("≥", ">=", "大于", "不小于")):
        return n, float("inf")
    if text.startswith((">", "大于")):
        return n, float("inf")
    return n, n


def _numeric_rule_subset(raw, op, want):
    lo, hi = _interval(raw)
    t = _interval(want)[0]
    if lo is None or hi is None or t is None:
        return False
    if op == "le":
        return lo >= float("-inf") and hi <= t
    if op == "lt":
        return lo >= float("-inf") and hi < t
    if op == "ge":
        return lo >= t and hi <= float("inf")
    if op == "gt":
        return lo > t and hi <= float("inf")
    return False


def _sampling_rule_matches(rule, rec):
    for cond in (rule or {}).get("match") or []:
        if not isinstance(cond, dict):
            return False
        field = str(cond.get("record_field") or "")
        if not field or field not in FIELDS:
            return False
        raw = clean(rec.get(field))
        op = str(cond.get("op") or "eq")
        if op == "in":
            values = [clean(x) for x in (cond.get("values") or []) if clean(x)]
            if not values:
                return False
            tokens = _tokens(raw)
            if not any(v == raw or v in tokens or (raw and raw in v) for v in values):
                return False
        elif op == "eq":
            want = clean(cond.get("value"))
            if not want or not (raw == want or want in _tokens(raw)):
                return False
        elif op == "contains":
            want = clean(cond.get("value"))
            if not want or want not in raw:
                return False
        elif op in ("le", "ge", "lt", "gt"):
            # Apply only when the record's entire range lies inside the rule range.
            # A record range spanning two sampling sub-ranges is ambiguous and must
            # be handled by an S5 combined rule, never by a guessed S6 value.
            if not _numeric_rule_subset(raw, op, cond.get("value")):
                return False
        else:
            return False
    return True


def apply_sampling_rules(rows, plan):
    """Apply declared sampling rules and field rules; no semantic inference."""
    rules = [r for r in (plan or {}).get("sampling_rules") or [] if isinstance(r, dict)]
    if rules:
        rules = sorted(rules, key=lambda r: -len(r.get("match") or []))
        for rec in rows:
            for rule in rules:
                if not _sampling_rule_matches(rule, rec):
                    continue
                for field, value in (rule.get("fields") or {}).items():
                    if field in SAMPLING_RULE_FIELDS and not clean(rec.get(field)):
                        rec[field] = clean(value)
    # R6 field rules are fill-empty supplements. They must run even when no
    # sampling_rules exist.
    for rec in rows:
        for rule in (plan or {}).get("field_rules") or []:
            if not _sampling_rule_matches(rule, rec):
                continue
            mode = str(rule.get("mode") or "fill_empty")
            for field, value in (rule.get("fields") or {}).items():
                if field not in FIELDS:
                    continue
                if field in ("项目名称", "标准要求"):
                    continue
                if mode == "fill_empty" and clean(rec.get(field)):
                    continue
                rec[field] = clean(value)
    return rows



def execute_plan(plan, chunks, category="", shared_supplements=None):
    if not isinstance(plan, dict):
        return []
    st = plan.get("source_type")
    if st == "table_plan_v2":
        cid = str(plan.get("chunk_id") or "")
        chunk = chunks.get(cid) or {}
        try:
            from table_execute_v2 import execute as execute_v2
            rows = execute_v2(plan, chunk)
        except Exception:
            return []
        return apply_sampling_rules(rows, plan)
    if st == "clause_plan":
        recs = plan.get("records") or []
        rows = [{f: clean(r.get(f)) for f in FIELDS} for r in recs if isinstance(r, dict)]
        # Merge S5 field_sources into clause records (same contract as table plans).
        fs = plan.get("field_sources") or {}
        for rec in rows:
            for f, src in fs.items():
                if f not in FIELDS or rec.get(f):
                    continue
                s = src.get("source_type")
                if s in ("inspection_table", "sampling_table"):
                    v = supplement_lookup(f, src, rec, chunks, category)
                else:
                    v = resolve_source(src, rec, [], 0, 0, [0], chunks)
                if v:
                    rec[f] = v
        for rec in rows:
            for f, v in list(rec.items()):
                rec[f] = _sanitize_value(v)
            rec["试验方法"] = _method_numbers(rec.get("试验方法"))
        return apply_sampling_rules(apply_supplements(rows, shared_supplements, chunks, category), plan)
    if st == "table_summary":
        rec = plan.get("record") or {}
        if not rec:
            rec = {"项目名称": plan.get("title") or "", "标准要求": plan.get("summary") or ""}
        rows = [{f: _sanitize_value(rec.get(f)) for f in FIELDS}]
        rows[0]["试验方法"] = _method_numbers(rows[0].get("试验方法"))
        return apply_sampling_rules(apply_supplements(rows, shared_supplements, chunks, category), plan)
    if st == "row_plan":
        rows = [{f: clean(r.get(f)) for f in FIELDS} for r in (plan.get("records") or []) if isinstance(r, dict)]
        fs = plan.get("field_sources") or {}
        for rec in rows:
            for f, src in fs.items():
                if f in FIELDS and not rec.get(f):
                    if str(src.get("source_type") or "") in ("clause", "sampling_clause", "requirement_clause", "document_meta", "common_evidence"):
                        v = _sanitize_value(src.get("value"))
                    else:
                        v = resolve_source(src, rec, [], 0, 0, [0], chunks)
                    if v:
                        rec[f] = v
            for f, v in list(rec.items()):
                rec[f] = _sanitize_value(v)
            rec["试验方法"] = _method_numbers(rec.get("试验方法"))
        rows = [r for r in rows if clean(r.get("项目名称")) and clean(r.get("标准要求"))]
        return apply_sampling_rules(apply_supplements(rows, shared_supplements, chunks, category), plan)
    # table_plan
    primary = plan.get("primary") or {}
    cid = str(primary.get("chunk_id") or primary.get("table_chunk_id") or primary.get("block_id") or "")
    c = chunks.get(cid) or {}
    ir = c.get("table_ir") or {}
    if ir.get("rows"):
        grid = [[clean(cell.get("text")) for cell in row] for row in ir["rows"]]
    else:
        grid = html_grid(c.get("html"))
    if not grid:
        return []
    hr = primary.get("header_rows") or plan.get("header_rows") or ir.get("header_rows") or [0]
    if not isinstance(hr, list):
        hr = [0]
    dr = primary.get("data_rows") or plan.get("data_rows") or {}
    start = int(dr.get("from", max(hr) + 1)) if isinstance(dr, dict) else max(hr) + 1
    end = dr.get("to") if isinstance(dr, dict) else None
    end = len(grid) - 1 if end in (None, "end") else int(end)
    rf = primary.get("row_filter") or plan.get("row_filter")
    items = primary.get("items") or plan.get("items") or []
    if not items:
        # S5 must provide items; never invent them in S6.
        return []
    field_sources = plan.get("field_sources") or {}
    supplements = plan.get("supplements") or []
    out = []
    row_indices = list(range(start, min(end, len(grid) - 1) + 1))
    if rf and not row_indices:
        row_indices = list(range(max(hr) + 1, len(grid)))
    if rf:
        # If the plan's data_rows accidentally excludes filtered rows, expand.
        matched = False
        for ri in row_indices:
            row = grid[ri]
            ok = True
            for cnd in rf.get("conditions") or []:
                try:
                    col = int(cnd.get("col"))
                except Exception:
                    continue
                val = clean(row[col]) if 0 <= col < len(row) else ""
                want = clean(cnd.get("value"))
                op = cnd.get("op") or "eq"
                if op == "eq" and val != want: ok = False
                if op == "in" and val not in [clean(x) for x in (cnd.get("values") or [])]: ok = False
                if op in ("ne", "!=") and val == want: ok = False
            if ok:
                matched = True
                break
        if not matched:
            row_indices = list(range(max(hr) + 1, len(grid)))
            # Re-check the filter on the expanded row range before dropping it.
            for ri in row_indices:
                row = grid[ri]
                ok = True
                for cnd in rf.get("conditions") or []:
                    try:
                        col = int(cnd.get("col"))
                    except Exception:
                        continue
                    val = clean(row[col]) if 0 <= col < len(row) else ""
                    want = clean(cnd.get("value"))
                    op = cnd.get("op") or "eq"
                    if op == "eq" and val != want: ok = False
                    if op == "in" and val not in [clean(x) for x in (cnd.get("values") or [])]: ok = False
                    if op in ("ne", "!=") and val == want: ok = False
                if ok:
                    matched = True
                    break
            if not matched:
                rf = None
    for ri in row_indices:
        row = grid[ri]
        if rf:
            ok = True
            for cnd in rf.get("conditions") or []:
                try:
                    col = int(cnd.get("col"))
                except Exception:
                    continue
                val = clean(row[col]) if 0 <= col < len(row) else ""
                want = clean(cnd.get("value"))
                op = cnd.get("op") or "eq"
                if op == "eq" and val != want: ok = False
                if op == "in" and val not in [clean(x) for x in (cnd.get("values") or [])]: ok = False
                if op in ("ne", "!=") and val == want: ok = False
            if not ok:
                continue
        for item in items:
            rec = {f: "" for f in FIELDS}
            rec["项目名称"] = clean(item.get("name"))
            try:
                col = int(item.get("col"))
            except Exception:
                continue
            rec["标准要求"] = clean(row[col]) if 0 <= col < len(row) else ""
            if 0 <= col < len(row):
                path_text = " ".join(item.get("header_path") or [])
                if col < len(ir.get("header_paths") or []):
                    path_text += " " + " ".join(ir.get("header_paths")[col])
                rec["标准要求"] = _apply_header_operator(rec["标准要求"], path_text)
                _apply_item_conditions(rec, item, path_text)
            rec["单位"] = clean(item.get("unit"))
            # conditions
            for cnd in primary.get("conditions") or plan.get("conditions") or []:
                f = cnd.get("field")
                if f in FIELDS:
                    try:
                        cc = int(cnd.get("col"))
                        if 0 <= cc < len(row):
                            rec[f] = clean(row[cc])
                    except Exception:
                        pass
            for group in primary.get("column_groups") or []:
                if "group" in item and item.get("group") != group.get("name"):
                    continue
                for f, v in (group.get("conditions") or {}).items():
                    if f in FIELDS:
                        rec[f] = clean(v)
            # field sources
            for f, src in field_sources.items():
                if f not in FIELDS:
                    continue
                st = src.get("source_type")
                if f == "项目名称" and rec.get("项目名称"):
                    continue
                if f == "单位" and rec.get("单位"):
                    continue
                if st in ("inspection_table", "sampling_table"):
                    v = supplement_lookup(f, src, rec, chunks, category)
                elif f == "标准要求" and st == "table_cell":
                    # per-item value column comes from items[].col, not a fixed source col
                    v = clean(row[col]) if 0 <= col < len(row) else ""
                else:
                    v = resolve_source(src, rec, grid, row, ri, hr, chunks,
                                       default_col=col if st == "table_cell" else None)
                if v:
                    rec[f] = v
            # shared supplements without explicit field_sources: fill matching field names
            for sup in supplements:
                sid = str(sup.get("chunk_id") or sup.get("table_chunk_id") or sup.get("block_id") or "")
                if not sid:
                    continue
                for f in sup.get("fields") or []:
                    if f in FIELDS and not rec.get(f):
                        v = supplement_lookup(f, {**sup, "chunk_id": sid}, rec, chunks, category)
                        if v:
                            rec[f] = v
            for cc in primary.get("context_columns") or []:
                f = cc.get("field")
                try:
                    cc_col = int(cc.get("col"))
                except Exception:
                    continue
                if f and 0 <= cc_col < len(row):
                    if f == "试验温度" or not rec.get(f):
                        rec[f] = clean(row[cc_col])
            for f, v in list(rec.items()):
                rec[f] = _sanitize_value(v)
            rec["试验方法"] = _method_numbers(rec.get("试验方法"))
            if rec["项目名称"] and rec["标准要求"] and len(rec["标准要求"]) <= 50:
                out.append(rec)
    return apply_sampling_rules(apply_supplements(out, shared_supplements, chunks, category), plan)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plans-dir", required=True)
    ap.add_argument("--chunks", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--categories", default=None)
    a = ap.parse_args()
    chunks = {c["chunk_id"]: c for c in json.loads(pathlib.Path(a.chunks).read_text(encoding="utf-8"))["chunks"]}
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    category_config = {}
    for cp in (
        pathlib.Path(__file__).resolve().parents[1] / ".." / "fanout" / "category_constraints.json",
        pathlib.Path("/home/grainuser/doc_parse_v2/fanout/category_constraints.json"),
    ):
        try:
            if cp.exists():
                category_config = json.loads(cp.read_text(encoding="utf-8"))
                break
        except Exception:
            category_config = {}
    summary = []
    for p in pathlib.Path(a.plans_dir).glob("*/plan.json"):
        cat = p.parent.name
        plan = json.loads(p.read_text(encoding="utf-8"))
        cat_name = str(plan.get("category") or cat)
        shared = plan.get("shared_supplements") or []
        records = []
        for pl in plan.get("plans") or []:
            records.extend(execute_plan(pl, chunks, cat_name, shared))
        # dedupe
        seen, uniq = set(), []
        for r in records:
            k = tuple(r.get(f) for f in FIELDS)
            if k not in seen:
                seen.add(k); uniq.append(r)
        for r in uniq:
            pos, direction = clean(r.get("取样位置")), clean(r.get("取样方向"))
            if direction and any(x in direction for x in ("从", "取样", "成品", "锻件")):
                if not pos or len(pos) < len(direction):
                    r["取样位置"] = direction
                r["取样说明"] = r.get("取样说明") or direction
                r["取样方向"] = ""
            elif direction:
                for term in ("弦向", "横向", "纵向", "径向", "轴向", "切向", "横截面", "纵截面"):
                    if term in direction and term in pos:
                        pos = pos.replace(term, "").strip(" ,，")
                        r["取样位置"] = pos
                        break
        # Never emit placeholder values or values absent from source evidence.
        all_hay = "\n".join((str(c.get("text") or "") + "\n" + str(c.get("html") or ""))
                             for c in chunks.values())
        for r in uniq:
            for f in ("材料牌号", "试验方法"):
                v = clean(r.get(f))
                if v and (("<" in v and ">" in v) or v not in all_hay):
                    r[f] = ""
        # Drop records without a concrete requirement; never synthesize it.
        uniq = [r for r in uniq if clean(r.get("标准要求"))]
        cat_cfg = category_config.get(cat_name) or category_config.get(cat) or {}
        if cat_cfg.get("fixed_temperature"):
            for r in uniq:
                r["试验温度"] = str(cat_cfg["fixed_temperature"])
        if cat_cfg.get("temperature_filter") == "low":
            def _low_temp(r):
                temp = clean(r.get("试验温度"))
                if not temp:
                    return True
                m = re.search(r"-?\d+(?:\.\d+)?", temp)
                return bool(m and float(m.group()) <= 0)
            uniq = [r for r in uniq if _low_temp(r)]
        d = out / cat; d.mkdir(parents=True, exist_ok=True)
        (d / "records.json").write_text(json.dumps(
            {"category": cat, "status": "ok" if uniq else "not_found", "records": uniq},
            ensure_ascii=False, indent=1), encoding="utf-8")
        summary.append({"category": cat, "records": len(uniq)})
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
