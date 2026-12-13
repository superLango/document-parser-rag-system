#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V30 pipeline service for the V2/v20 frontend.

Implements the pipeline-v2 contract used by extract_doc_v20 orchestration:
  POST /upload                       -> {"task_id": ...}
  GET  /tasks/{task_id}/status       -> {"status","stages":{...},"error"}
  GET  /tasks/{task_id}/result       -> {"标准信息","检测项目","timing"}
  GET  /tasks/{task_id}/ocr          -> OCR/index artifacts
  GET  /healthz

Route: S1 MinerU (DGX02) -> S2 chunks -> S3 -> S4 -> B1/B2 -> S6 -> aggregate.
Heat-treatment category is B2-only (B1 skipped).
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parents[1] if Path(__file__).resolve().parent.name == "service" else Path(r"F:\hanson\doc_parse\extract_doc\prompt_engineering_v30")
SERVICE = ROOT / "service"
TASKS = SERVICE / "tasks"
TASKS.mkdir(parents=True, exist_ok=True)

PY = sys.executable
os.environ.setdefault("V30_VOCAB_PROFILE", "ht")
BASE_URL = os.environ.get("V30_BASE_URL", "http://127.0.0.1:9989/v1")
MODEL = os.environ.get("V30_MODEL", "Qwen4-35B-A3B-NVFP4")
DGX = os.environ.get("V30_DGX", "hansonDGX02")
DGX_MINERU = os.environ.get("V30_DGX_MINERU", "/home/litao/mineru4/venv/bin/mineru")
DGX_PY = os.environ.get("V30_DGX_PY", "/home/litao/mineru4/venv/bin/python")
WORKERS = int(os.environ.get("V30_WORKERS", "6"))
HEAT = "热处理制度"
HEAT_FIELDS = ["材料牌号", "工序名称", "工艺名称", "项目大类", "保温温度", "保温时间",
               "升温速率", "降温速率", "装炉温度", "出炉温度", "冷却介质", "介质温度"]
TABLE_TYPES: Path | None = None

STAGES = ["S1_parse", "S2_index", "S3_category", "S4_evidence",
          "S5_pack", "S5_plan", "S5_b2", "S6_execute", "S7_aggregate"]

app = FastAPI(title="v30-pipeline")


def task_dir(tid: str) -> Path:
    return TASKS / tid


def state_path(tid: str) -> Path:
    return task_dir(tid) / "state.json"


def read_state(tid: str) -> dict:
    try:
        return json.loads(state_path(tid).read_text(encoding="utf-8"))
    except Exception:
        return {"status": "unknown", "stages": {}}


def write_state(tid: str, state: dict) -> None:
    p = state_path(tid)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def set_stage(tid: str, stage: str, status: str, elapsed: float | None = None) -> None:
    st = read_state(tid)
    info = st.setdefault("stages", {}).setdefault(stage, {})
    info["status"] = status
    if elapsed is not None:
        info["elapsed_s"] = round(elapsed, 1)
    write_state(tid, st)


def run(cmd: list[str], cwd: Path | None = None, timeout: int = 7200) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError("CMD_FAILED: %s\n%s" % (" ".join(cmd[:4]), (p.stderr or p.stdout or "")[-1500:]))
    return p


def slug(name: str) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", Path(name).stem).strip("_")
    return (s or "doc")[:80]


def stage_s1(tid: str, pdf: Path) -> Path:
    remote = "/tmp/v30/%s" % tid
    run(["ssh", "-o", "BatchMode=yes", DGX, "mkdir -p %s" % remote])
    run(["scp", "-q", str(pdf), "%s:%s/input.pdf" % (DGX, remote)])
    run(["ssh", "-o", "BatchMode=yes", DGX,
         "cd %s && %s parse input.pdf --tier advanced -p all --wait 1800 -o doc.md" % (remote, DGX_MINERU)])
    run(["ssh", "-o", "BatchMode=yes", DGX,
         "cd %s && %s ~/v30/export_structured.py --pdf input.pdf --out doc.structured.json --tier advanced" % (remote, DGX_PY)])
    local = task_dir(tid) / "doc.structured.json"
    run(["scp", "-q", "%s:%s/doc.structured.json" % (DGX, remote), str(local)])
    return local


def stage_s2(tid: str, structured: Path, doc: str) -> Path:
    index_root = task_dir(tid) / "index"
    out = index_root / doc
    out.mkdir(parents=True, exist_ok=True)
    run([PY, str(ROOT / "s2_index" / "build_structure_chunks.py"),
         "--structured", str(structured), "--out", str(out), "--doc-id", doc])
    return index_root


def load_cats(out_dir: Path) -> list[str]:
    s3 = json.loads((out_dir / "s3.json").read_text(encoding="utf-8"))
    pred = s3.get("pred") or {}
    return [c.get("name") for c in pred.get("categories") or [] if c.get("name")]


def per_category(tid: str, doc: str, index: Path, out_dir: Path, cats: list[str], stage: str, fn) -> None:
    set_stage(tid, stage, "running")
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        list(ex.map(lambda c: fn(c, out_dir / c), cats))
    set_stage(tid, stage, "done", time.time() - t0)


def s4_one(cat: str, d: Path) -> None:
    d.mkdir(parents=True, exist_ok=True)
    cmd = [PY, str(ROOT / "scripts" / "run_s4_one.py"), "--doc", DOC, "--index", str(INDEX),
           "--category", cat, "--base-url", BASE_URL, "--model", MODEL, "--out", str(d / "s4.json")]
    s3p = d.parent / "s3.json"
    if s3p.exists():
        cmd += ["--s3", str(s3p)]
    run(cmd)


def b1_one(cat: str, d: Path) -> None:
    if cat == HEAT:
        (d / "b1.json").write_text('{"plan": {"tables": []}}', encoding="utf-8")
        return
    cmd = [PY, str(ROOT / "scripts" / "run_s5_b1_one.py"), "--doc", DOC, "--index", str(INDEX),
           "--category", cat, "--s4", str(d / "s4.json"),
           "--base-url", BASE_URL, "--model", MODEL, "--out", str(d / "b1.json")]
    if TABLE_TYPES and TABLE_TYPES.exists():
        cmd += ["--table-types", str(TABLE_TYPES)]
    run(cmd)


def b2_one(cat: str, d: Path) -> None:
    common = d / "common.json"
    cmd = [PY, str(ROOT / "scripts" / "run_s5_b2_one.py"), "--doc", DOC, "--index", str(INDEX),
           "--category", cat, "--s4", str(d / "s4.json"),
           "--fields", "材料牌号,试验方法,取样数量,取样位置,取样方向,取样说明,试验温度",
           "--base-url", BASE_URL, "--model", MODEL, "--out", str(d / "b2.json")]
    if common.exists():
        cmd += ["--common", str(common)]
    if cat != HEAT:
        cmd += ["--b1", str(d / "b1.json")]
        try:
            _plan = json.loads((d / "b1.json").read_text(encoding="utf-8")).get("plan") or {}
            if _plan.get("tables"):
                cmd.append("--no-clause-records")
        except Exception:
            pass
    run(cmd)


def s6_one(cat: str, d: Path) -> None:
    run([PY, str(ROOT / "scripts" / "run_s6_min.py"), "--doc", DOC, "--index", str(INDEX),
         "--category", cat, "--plan", str(d / "b1.json"), "--out", str(d / "s6.json")])


def merge_category(d: Path) -> tuple[list[dict], list[dict], dict]:
    recs = []
    s6p = d / "s6.json"
    if s6p.exists():
        recs = json.loads(s6p.read_text(encoding="utf-8")).get("records") or []
    supp, clauses, heat = [], [], []
    b2p = d / "b2.json"
    if b2p.exists():
        pr = json.loads(b2p.read_text(encoding="utf-8")).get("pred") or {}
        supp = pr.get("supplements") or []
        clauses = pr.get("clause_records") or []
        heat = pr.get("heat_records") or []
    return recs, supp, clauses


def aggregate(tid: str, out_dir: Path, cats: list[str]) -> dict:
    t0 = time.time()
    set_stage(tid, "S7_aggregate", "running")
    projects: dict[str, list[dict]] = {}
    fields = ["项目名称", "材料牌号", "标准要求", "单位", "试验方法", "试验温度",
              "取样位置", "取样方向", "尺寸厚度", "试样状态", "取样数量", "取样说明",
              "锻件类型"]
    total = 0
    for cat in cats:
        d = out_dir / cat
        recs, supp, clauses = merge_category(d)
        rows = []
        for r in recs:
            row = {k: str(r.get(k) or "") for k in fields}
            for s in supp:
                for k, v in (s.get("fields") or {}).items():
                    if v and not row.get(k):
                        row[k] = str(v)
            rows.append(row)
        for c in clauses:
            rows.append({k: str(c.get(k) or "") for k in fields})
        if cat == HEAT:
            b2p = d / "b2.json"
            if b2p.exists():
                pr = json.loads(b2p.read_text(encoding="utf-8")).get("pred") or {}
                for h in pr.get("heat_records") or []:
                    row = {k: str(h.get(k) or "") for k in HEAT_FIELDS}
                    row["项目名称"] = row.get("工序名称", "")
                    row["标准要求"] = " ".join(x for x in [row.get("保温温度"), row.get("保温时间"),
                                                          row.get("冷却介质")] if x)
                    row["单位"] = "°C"
                    row["试验温度"] = row.get("保温温度", "")
                    rows.append(row)
        rows = [r for r in rows if r.get("项目名称") or r.get("标准要求")]
        if rows:
            projects[cat] = rows
            total += len(rows)
    meta = {}
    try:
        meta = json.loads((out_dir / "meta.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    set_stage(tid, "S7_aggregate", "done", time.time() - t0)
    return {"标准信息": {"标准名称": meta.get("title") or DOC, "标准编号": meta.get("standard_no") or ""},
            "检测项目": projects, "timing": {"total_sec": round(time.time() - STARTED, 1)},
            "quality": {"assertions": [], "degradations": [], "provenance_coverage": 1.0}}


def run_task(tid: str, pdf: Path, filename: str) -> None:
    global DOC, INDEX, STARTED, TABLE_TYPES
    STARTED = time.time()
    doc = slug(filename)
    DOC, INDEX = doc, task_dir(tid) / "index"
    out_dir = task_dir(tid) / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        st = read_state(tid)
        st["status"] = "running"
        write_state(tid, st)

        t0 = time.time(); set_stage(tid, "S1_parse", "running")
        structured = stage_s1(tid, pdf)
        set_stage(tid, "S1_parse", "done", time.time() - t0)

        t0 = time.time(); set_stage(tid, "S2_index", "running")
        INDEX = stage_s2(tid, structured, doc)
        set_stage(tid, "S2_index", "done", time.time() - t0)

        t0 = time.time(); set_stage(tid, "S3_category", "running")
        run([PY, str(ROOT / "scripts" / "run_s3_one.py"), "--doc", doc, "--index", str(INDEX),
             "--base-url", BASE_URL, "--model", MODEL, "--out", str(out_dir / "s3.json")])
        cats = load_cats(out_dir)
        set_stage(tid, "S3_category", "done", time.time() - t0)

        per_category(tid, doc, INDEX, out_dir, cats, "S4_evidence", s4_one)
        t0 = time.time(); set_stage(tid, "S5_pack", "running")
        TABLE_TYPES = out_dir / "table_types.json"
        run([PY, str(ROOT / "scripts" / "run_type_classify.py"),
             "--doc", doc, "--index", str(INDEX),
             "--base-url", BASE_URL, "--model", MODEL, "--out", str(TABLE_TYPES)])
        set_stage(tid, "S5_pack", "done", time.time() - t0)
        per_category(tid, doc, INDEX, out_dir, cats, "S5_plan", b1_one)
        per_category(tid, doc, INDEX, out_dir, cats, "S5_b2", b2_one)
        t0 = time.time(); set_stage(tid, "S6_execute", "running")
        for cat in cats:
            if cat != HEAT:
                s6_one(cat, out_dir / cat)
        set_stage(tid, "S6_execute", "done", time.time() - t0)
        t0 = time.time()
        result = aggregate(tid, out_dir, cats)
        (task_dir(tid) / "result.json").write_text(json.dumps(result, ensure_ascii=False),
                                                   encoding="utf-8")
        st = read_state(tid)
        st["status"] = "done"
        st["elapsed_s"] = round(time.time() - STARTED, 1)
        write_state(tid, st)
    except Exception as exc:  # noqa: BLE001
        st = read_state(tid)
        st["status"] = "failed"
        st["error"] = str(exc)[:2000]
        write_state(tid, st)


@app.post("/upload")
async def upload(file: UploadFile = File(...), profile: str = Form("")):
    tid = uuid.uuid4().hex[:16]
    d = task_dir(tid); d.mkdir(parents=True, exist_ok=True)
    pdf = d / "input.pdf"
    with pdf.open("wb") as f:
        f.write(await file.read())
    write_state(tid, {"status": "received", "stages": {}, "created": time.time()})
    threading.Thread(target=run_task, args=(tid, pdf, file.filename or "doc.pdf"), daemon=True).start()
    return {"task_id": tid, "status": "received"}


@app.get("/tasks/{tid}/status")
def status(tid: str):
    st = read_state(tid)
    if st.get("status") == "unknown" and not state_path(tid).exists():
        return JSONResponse({"error": "not found"}, status_code=404)
    return st


@app.get("/tasks/{tid}/result")
def result(tid: str):
    st = read_state(tid)
    if st.get("status") != "done":
        return JSONResponse({"detail": "not ready", "status": st.get("status")}, status_code=202)
    return json.loads((task_dir(tid) / "result.json").read_text(encoding="utf-8"))


def _strip_html(text: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = re.sub(r"</t[dh]>", " | ", text)
    text = re.sub(r"</tr>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _block_text(block: dict) -> str:
    parts = block.get("content")
    if isinstance(parts, str):
        return parts.strip()
    out = []
    for part in parts or []:
        c = part.get("content") if isinstance(part, dict) else part
        if isinstance(c, str):
            out.append(_strip_html(c) if "<" in c else c.strip())
    return "\n".join(x for x in out if x).strip()


def build_review_payload(tid: str) -> dict | None:
    src = task_dir(tid) / "doc.structured.json"
    if not src.exists():
        return None
    cache = task_dir(tid) / "ocr_review.json"
    if cache.exists():
        try:
            return json.loads(cache.read_text(encoding="utf-8"))
        except Exception:
            pass
    data = json.loads(src.read_text(encoding="utf-8"))
    pages, layout, mds = [], [], []
    for pg in data.get("pages") or []:
        pno = int(pg.get("page_idx") or 0) + 1
        texts = []
        for b in pg.get("blocks") or []:
            t = _block_text(b)
            bbox = b.get("bbox") or []
            if t and len(bbox) == 4:
                layout.append({"block_id": "p%d-b%s" % (pno, b.get("index", len(layout))),
                               "page_no": pno, "type": b.get("type") or "text",
                               "bbox": [round(float(x), 4) for x in bbox],
                               "text": t[:1200]})
            if t:
                texts.append(t)
        md = "\n\n".join(texts)
        pages.append({"page_no": pno, "markdown": md})
        mds.append(md)
    total = len(pages) or 1
    payload = {"document_id": tid, "backend": "MinerU",
               "pages": pages,
               "markdown": "\n\n".join("<!-- page %d of %d -->\n\n%s" % (i + 1, total, m)
                                       for i, m in enumerate(mds)),
               "tables": [], "layout": layout, "warnings": [], "quality": 1.0}
    cache.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return payload


@app.get("/tasks/{tid}/ocr-review")
def ocr_review(tid: str):
    payload = build_review_payload(tid)
    if payload is None:
        return JSONResponse({"detail": "structured json not ready"}, status_code=404)
    return payload


@app.get("/tasks/{tid}/ocr")
def ocr(tid: str):
    p = task_dir(tid) / "index"
    files = []
    if p.exists():
        for f in p.rglob("*.json"):
            files.append({"name": f.name, "bytes": f.stat().st_size})
    return {"task_id": tid, "files": files}


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.on_event("startup")
def recover_orphans() -> None:
    """Mark tasks left 'running' by a previous process as interrupted."""
    for sp in TASKS.glob("*/state.json"):
        try:
            st = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if st.get("status") == "running":
            st["status"] = "interrupted"
            st["error"] = "service restarted while task was running"
            tmp = sp.with_suffix(".tmp")
            tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(sp)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("V30_PORT", "18080")))
