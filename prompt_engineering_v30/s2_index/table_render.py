#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""表格块统一渲染：Stage3 索引的表格网格 → 坐标化网格文本。

两条链路共用本实现，避免表格在各自环节各渲染一套：
  - B1/B2 route_b：冻结版表格文本（TABLE 头 + [R{r}|C{c}] 单元格，单格 80 字、80 行）
  - S3 索引：表格块同样渲染成坐标化网格（默认不截断，整篇输入）

输入 table 为 Stage3 索引里 table block 的 table 字典：
  {"rows": [[{"text","row","col","rowspan","colspan","anchor"}, ...], ...],
   "n_rows","n_cols","spans","header_paths", ...}
rows 已是 span 展开网格（非锚点单元格复制了锚点文本）。
"""
from __future__ import annotations


def render_table_grid(table, table_id="", title="", max_rows=0, max_cell_chars=0,
                      with_header=True):
    """渲染成坐标化网格文本。

    max_rows:       0 = 不限制行数（B1 冻结版用 80）
    max_cell_chars: 0 = 不截断单元格文本（B1 冻结版用 80）
    with_header:    是否输出 "TABLE <id> | <title>" 头行
    """
    table = table or {}
    rows = table.get("rows") or []
    lines = []
    if with_header:
        lines.append("TABLE %s | %s" % (table_id or table.get("table_id") or "", title or ""))
    limit = len(rows) if not max_rows else min(max_rows, len(rows))
    for ri in range(limit):
        row = rows[ri] or []
        cells = []
        for ci, c in enumerate(row):
            txt = c.get("text") if isinstance(c, dict) else c
            txt = str(txt or "").strip()
            if not txt:
                continue
            if max_cell_chars:
                txt = txt[:max_cell_chars]
            cells.append("[R%d|C%d]%s" % (ri, ci, txt))
        if cells:
            lines.append(" ".join(cells))
    return "\n".join(lines)


def strip_cell_coords(line):
    """把一行里的 [Rr|Cc] 坐标去掉、只留单元格文本（用于生成可逐字抄出的 quote）。"""
    import re
    return re.sub(r"\[R\d+\|C\d+\]", "", line or "").strip()
