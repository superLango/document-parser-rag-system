"""Span-aware table IR expansion reused by the structure-aware index."""
import re
from html.parser import HTMLParser

HEADER_WORDS = re.compile(
    r"项目|名称|牌号|要求|单位|指标|性能|温度|条件|方向|位置|数量|"
    r"元素|含量|规格|尺寸|厚度|试验|方法|标准|级别|状态|"
    r"item|name|grade|requirement|unit|value|temperature|condition"
    r"|method|size|thickness|level|state",
    re.I,
)
DIRECTION_TERMS = ["弦向", "横向", "纵向", "径向", "轴向", "切向", "横截面", "纵截面"]


def clean(v):
    return re.sub(r"\s+", " ", str(v or "")).strip()


class _TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None
        self.buf = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            a = dict(attrs)
            self.cell = {"text": "", "colspan": int(a.get("colspan") or 1),
                         "rowspan": int(a.get("rowspan") or 1)}
        elif tag == "br" and self.cell is not None:
            self.buf.append(" ")

    def handle_data(self, data):
        if self.cell is not None:
            self.buf.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.cell["text"] = clean("".join(self.buf))
            self.buf = []
            self.row.append(self.cell)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def _grid_from_html(html):
    parser = _TableParser()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:
        pass
    raw = parser.rows
    if not raw:
        return {"rows": [], "spans": [], "n_rows": 0, "n_cols": 0, "anchors": {}}
    anchors, occupied = {}, {}
    ncols = 0
    for r, row in enumerate(raw):
        c = 0
        for cell in row:
            while (r, c) in occupied:
                c += 1
            rs = max(1, min(200, int(cell.get("rowspan") or 1)))
            cs = max(1, min(200, int(cell.get("colspan") or 1)))
            anchors[(r, c)] = {"row": r, "col": c, "rowspan": rs, "colspan": cs,
                               "text": clean(cell.get("text"))}
            for rr in range(r, r + rs):
                for cc in range(c, c + cs):
                    if rr < len(raw):
                        occupied.setdefault((rr, cc), (r, c))
            ncols = max(ncols, c + cs)
            c += cs
    span_rows = []
    for r in range(len(raw)):
        row_cells = []
        for c in range(ncols):
            ar, ac = occupied.get((r, c), (r, c))
            a = anchors.get((ar, ac))
            if a is None:
                row_cells.append({"text": "", "row": r, "col": c, "rowspan": 1,
                                  "colspan": 1, "anchor": False})
            elif (ar, ac) == (r, c):
                row_cells.append({"text": a["text"], "row": r, "col": c,
                                  "rowspan": a["rowspan"], "colspan": a["colspan"],
                                  "anchor": True})
            else:
                row_cells.append({"text": a["text"], "row": ar, "col": ac,
                                  "rowspan": a["rowspan"], "colspan": a["colspan"],
                                  "anchor": False})
        span_rows.append(row_cells)
    spans = [{"row": a["row"], "col": a["col"], "rowspan": a["rowspan"],
              "colspan": a["colspan"], "text": a["text"]}
             for a in anchors.values() if a["rowspan"] > 1 or a["colspan"] > 1]
    return {"rows": span_rows, "spans": spans, "n_rows": len(raw),
            "n_cols": ncols, "anchors": anchors}


def _condition_like(text):
    t = clean(text)
    return bool(re.search(r"温度|室温|高温|低温|厚度|直径|尺寸|截面|方向|位置|状态|试样|"
                          r"淬火|回火|加热|冷却|保温|固溶|时效|成品|分析|"
                          r"(?:≤|≥|<|>)\s*[0-9.]+\s*(?:mm|°C|℃)", t, re.I)
                 or re.search(r"[0-9.]+\s*(?:mm|°C|℃)", t))


def _guess_header_rows(rows, anchors, ncols):
    if not rows:
        return 0

    def row_vals(r):
        starts = [c for c in range(ncols) if (r, c) in anchors]
        return [clean(anchors[(r, c)]["text"]) for c in starts if anchors[(r, c)]["text"]]

    def numeric_frac(vals):
        if not vals:
            return 0.0
        return sum(1 for v in vals if re.match(r"^[<>≤≥±]?\s*\d", v)) / len(vals)

    def is_data_cell(v):
        # comparator/number/range values are data even when they carry units (≥220MPa)
        if re.match(r"^[<>≤≥±]\s*\d", v):
            return True
        if re.search(r"\d\s*[~-]\s*\d", v):
            return True
        # unit-bearing labels (350°C拉伸 / 室温(23±5°C) / t≤150mm) are header-ish
        if re.search(r"(°C|℃|mm|kg|MPa|%|级)", v):
            return False
        return bool(re.match(r"^\d+(\.\d+)?$", v))

    def is_perf_name(v):
        return bool(re.search(
            r"(强度|伸长率|收缩率|硬度|冲击|塑性|屈服|抗拉|伸长|断面|Rp|Rm|ReH|A\s*\(|Z\s*\(|ψ)",
            str(v or "")))

    first_vals = row_vals(0)
    data_like = sum(1 for v in first_vals if is_data_cell(v))
    # continuation table without header: row0 starts with a performance name and
    # contains comparator values
    if first_vals and data_like >= 2 and is_perf_name(first_vals[0]):
        return 0

    hn = 1
    for r in range(1, min(4, len(rows))):
        vals = row_vals(r)
        if not vals:
            hn = r + 1
            continue
        first = clean(anchors[(r, 0)]["text"]) if (r, 0) in anchors else ""
        prev = clean(anchors[(r - 1, 0)]["text"]) if (r - 1, 0) in anchors else ""
        repeated = bool(first) and first == prev
        first = clean(anchors[(r, 0)]["text"]) if (r, 0) in anchors else ""
        prev = clean(anchors[(r - 1, 0)]["text"]) if (r - 1, 0) in anchors else ""
        repeated = bool(first) and first == prev
        if any(is_data_cell(v) for v in vals):
            # sub-header row like ≤130mm / >130mm under a repeated label,
            # followed by a data row whose first cell is a performance name
            next_first = ""
            if r + 1 < len(rows) and (r + 1, 0) in anchors:
                next_first = clean(anchors[(r + 1, 0)]["text"])
            if is_perf_name(next_first) and r <= 2 and (not prev or repeated):
                hn = r + 1
                continue
            if repeated and is_perf_name(next_first):
                hn = r + 1
                continue
            break
        # colspan in the row above => grouped header extends downward
        colspan_above = any(
            (anchors[(r - 1, c)].get("colspan") or 1) > 1
            for c in range(ncols) if (r - 1, c) in anchors
        )
        # most columns still textual => header row
        textual = len(vals) >= max(1, ncols * 0.5)
        if colspan_above or repeated or textual:
            hn = r + 1
        else:
            break
    return max(1, min(hn, 3)) if rows else 0


def _header_paths(rows, anchors, hn, ncols):
    out = []
    for c in range(ncols):
        seq, seen = [], set()
        for r in range(min(hn, len(rows))):
            ar, ac = rows[r][c]["row"], rows[r][c]["col"]
            if (ar, ac) in seen:
                continue
            seen.add((ar, ac))
            text = clean((anchors.get((ar, ac)) or {}).get("text"))
            if text and (not seq or seq[-1] != text):
                seq.append(text)
        out.append(seq)
    return out


def table_ir_from_html(html):
    grid = _grid_from_html(html)
    if not grid.get("rows"):
        return None
    hn = _guess_header_rows(grid["rows"], grid["anchors"], grid["n_cols"])
    return {
        "n_rows": grid["n_rows"],
        "n_cols": grid["n_cols"],
        "header_rows": hn,
        "header_paths": _header_paths(grid["rows"], grid["anchors"], hn, grid["n_cols"]),
        "rows": grid["rows"],
        "spans": grid["spans"],
        "raw_html": html,
    }
