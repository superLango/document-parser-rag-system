#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Select 100 Chinese parsed docs on DGX01, stage PDF + structured JSON."""
import glob
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys

HOME = os.path.expanduser("~")
STAGE = os.path.join(HOME, "v30_corpus_100")
EXPORT = os.path.join(HOME, "v30", "export_structured.py")
CJK = re.compile(r"[\u4e00-\u9fff]")
TARGET = int(sys.argv[1]) if len(sys.argv) > 1 else 100


def adv_path(sha):
    g = glob.glob(os.path.join(HOME, ".mineru/doclib/parsed", sha[:2], sha, "advanced", "*.json"))
    return g[0] if g else None


def cjk_in(path, limit=80000):
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception:
        return 0
    txt = json.dumps(d.get("pages") or d.get("blocks") or [], ensure_ascii=False)[:limit]
    return len(CJK.findall(txt))


def main():
    os.makedirs(STAGE, exist_ok=True)
    con = sqlite3.connect(os.path.join(HOME, ".mineru/doclib.db"))
    rows = con.execute(
        "select f.sha256,f.path,f.filename,f.size_bytes from files f "
        "join docs d on d.sha256=f.sha256 "
        "where f.ext='pdf' and f.size_bytes between 30000 and 15000000"
    ).fetchall()
    seen_sha, seen_name, picked = set(), set(), []
    for sha, path, name, size in rows:
        if sha in seen_sha or name in seen_name:
            continue
        if not os.path.exists(path):
            continue
        ap = adv_path(sha)
        if not ap:
            continue
        if cjk_in(ap) < 300:
            continue
        seen_sha.add(sha)
        seen_name.add(name)
        picked.append((sha, path, name, size, ap))
        if len(picked) >= TARGET:
            break

    manifest = []
    for sha, src, name, size, ap in picked:
        d = os.path.join(STAGE, sha)
        os.makedirs(d, exist_ok=True)
        pdf = os.path.join(d, "input.pdf")
        if not os.path.exists(pdf):
            shutil.copy2(src, pdf)
        structured = os.path.join(d, "doc.structured.json")
        if not os.path.exists(structured):
            r = subprocess.run([sys.executable, EXPORT, "--pdf", pdf, "--out", structured,
                                "--tier", "advanced"], capture_output=True, text=True)
            if r.returncode != 0:
                print("EXPORT_FAIL", name, (r.stderr or r.stdout)[-300:])
                shutil.rmtree(d, ignore_errors=True)
                continue
        manifest.append({"sha256": sha, "filename": name, "pdf": pdf,
                         "structured": structured, "size": os.path.getsize(pdf)})

    with open(os.path.join(STAGE, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    total = sum(m["size"] for m in manifest)
    sjson = sum(os.path.getsize(m["structured"]) for m in manifest)
    print(json.dumps({"docs": len(manifest), "pdf_bytes": total, "structured_bytes": sjson,
                      "stage": STAGE}, ensure_ascii=False))


if __name__ == "__main__":
    main()
