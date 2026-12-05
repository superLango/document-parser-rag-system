#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V2 S1 附加步骤：从 MinerU doclib 缓存导出结构化表格 JSON。

MinerU 4.x 的 md 渲染会把"简单表"降级为 Markdown 管道表，但 doclib 缓存
(~/.mineru/doclib/parsed/<sha>/<tier>/*.json) 里保留了 table_body HTML（含
colspan/rowspan）。本脚本按 PDF sha256 找到缓存，合并页，输出 structured.json，
供 S2 用 HTML 表替换 md 管道表。

用法：
  python export_structured.py --pdf xxx.pdf --out md/xxx.structured.json [--tier advanced]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

DOCLIB_PARSED = Path.home() / ".mineru" / "doclib" / "parsed"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_cache_file(f: Path) -> dict | None:
    try:
        return json.loads(f.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None


def _pick_cache_file(files: list[Path], md_mtime: float | None = None) -> Path | None:
    """选择"同一次 parse"的缓存文件：优先 md 时间附近的文件（单文件含全页），
    不跨解析版本合并页，避免混入历史/额外表。"""
    if not files:
        return None
    if md_mtime is None:
        return max(files, key=lambda x: x.stat().st_mtime)
    cands = []
    for f in files:
        m = f.stat().st_mtime
        # 同一 parse 的缓存写在 md 之前/同时（允许少量偏差）；窗口内优先
        if m <= md_mtime + 120 and m >= md_mtime - 7200:
            cands.append(f)
    if not cands:
        cands = files
    # 页数多的文件优先（完整全文 parse），其次 mtime 最新
    def _key(f: Path):
        d = _load_cache_file(f) or {}
        return (len(d.get("pages") or []), f.stat().st_mtime)
    return max(cands, key=_key)


def export_structured(pdf: Path, tier: str = "advanced", md: Path | None = None) -> dict:
    pdf = pdf.resolve()
    if not pdf.exists():
        raise FileNotFoundError(str(pdf))
    sha = sha256_file(pdf)
    cache_dir = DOCLIB_PARSED / sha[:2] / sha / tier
    files = sorted(cache_dir.glob("*.json")) if cache_dir.exists() else []
    if not files:
        raise FileNotFoundError(f"mineru doclib cache not found: {cache_dir}")

    md_mtime = md.stat().st_mtime if md and md.exists() else None
    chosen = _pick_cache_file(files, md_mtime)
    data = _load_cache_file(chosen) if chosen else None
    if not data or not (data.get("pages")):
        raise FileNotFoundError(f"mineru structured cache empty: {chosen}")
    raw_pages = list(data.get("pages") or [])
    # 缓存额外表处理：同一 (caption, 表格 HTML) 只保留第一份（通用去重）
    seen_tables = set()
    pages = []
    removed = 0
    for pg in raw_pages:
        blocks = []
        for b in pg.get("blocks") or []:
            if b.get("type") != "table":
                blocks.append(b)
                continue
            caption = ""
            html = ""
            for part in b.get("content") or []:
                if part.get("type") == "table_caption":
                    c = part.get("content")
                    caption = " ".join(
                        str(x.get("content") if isinstance(x, dict) else x)
                        for x in c) if isinstance(c, list) else str(c or "")
                elif part.get("type") == "table_body":
                    c = part.get("content")
                    html = c if isinstance(c, str) else "".join(
                        str(x.get("content") if isinstance(x, dict) else x)
                        for x in (c or []))
            html_key = "".join(str(html).split())
            key = ("html", html_key) if html_key else ("caption", caption.strip())
            if html_key and len(html_key) >= 20:
                key = ("html", html_key)
            if key in seen_tables:
                removed += 1
                continue
            seen_tables.add(key)
            blocks.append(b)
        pages.append(dict(pg, blocks=blocks))
    table_count = sum(1 for pg in pages for b in pg.get("blocks") or []
                      if b.get("type") == "table")
    return {
        "schema": "mineru.structured.v1",
        "source_pdf": str(pdf),
        "sha256": sha,
        "tier": tier,
        "pages": pages,
        "stats": {"pages": len(pages), "tables": table_count,
                  "removed_duplicate_tables": removed},
        "source_cache_file": str(chosen),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Export MinerU structured tables (HTML) from doclib cache")
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tier", default="advanced")
    ap.add_argument("--md", default=None, help="md path（用于匹配同一次 parse 的缓存）")
    a = ap.parse_args()
    try:
        data = export_structured(Path(a.pdf), a.tier,
                                 Path(a.md) if a.md else None)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(out.resolve()),
                      "stats": data["stats"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
