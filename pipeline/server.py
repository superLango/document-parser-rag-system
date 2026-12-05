#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档解析流水线服务（S1 MinerU → S2 索引 → S3 类别 → S4 证据 → S5 计划 → S6 执行 → S7 聚合）

接口：
  POST /upload                      multipart 上传文档 → {task_id, status}
  GET  /tasks/<task_id>/status      任务状态（逐节点状态/耗时/错误）
  GET  /tasks/<task_id>/result      结果（标准信息 + 检测项目 12 字段记录）
  GET  /health

配置（环境变量）：
  PIPELINE_BASE        仓库根（默认 ~/doc_parse_v2）
  PIPELINE_TASKS       任务目录（默认 <BASE>/pipeline/tasks）
  PIPELINE_PORT        监听端口（默认 18080）
  PIPELINE_CALLBACK_URL 解析完成回调地址（为空则跳过，记录 skipped_no_url）
  PIPELINE_PYTHON      python3
  PIPELINE_MINERU      mineru CLI 路径
"""
import hashlib
import json
import os
import re
import subprocess
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import urllib.request

BASE = os.environ.get("PIPELINE_BASE", os.path.expanduser("~/doc_parse_v2"))
TASKS = os.environ.get("PIPELINE_TASKS", os.path.join(BASE, "pipeline", "tasks"))
PORT = int(os.environ.get("PIPELINE_PORT", "18080"))
CALLBACK_URL = os.environ.get("PIPELINE_CALLBACK_URL", "").strip()
PY = os.environ.get("PIPELINE_PYTHON", "python3")
MINERU = os.environ.get("PIPELINE_MINERU", os.path.expanduser("~/mineru4/venv/bin/mineru"))
STEPS = os.path.join(BASE, "pipeline", "steps")
OCR_CACHE = os.environ.get("PIPELINE_OCR_CACHE", os.path.join(BASE, "pipeline", "ocr_cache"))
ROUTE_B_MODE = os.environ.get("PIPELINE_ROUTE_B", "0") == "1"
ROUTE_B_DIR = os.environ.get("PIPELINE_ROUTE_B_DIR", os.path.join(BASE, "route_b"))
ROUTE_C_MODE = os.environ.get("PIPELINE_ROUTE_C", "0") == "1"
ROUTE_C_DIR = os.environ.get("PIPELINE_ROUTE_C_DIR", os.path.join(os.path.expanduser("~"), "route_c"))

STAGES = ["S1_parse", "S2_index", "S3_category", "S4_evidence",
          "S5_pack", "S5_plan", "S6_execute", "S7_aggregate"]
FIELDS = ["材料牌号", "项目名称", "标准要求", "单位", "试验方法", "尺寸厚度",
          "试样状态", "取样位置", "取样方向", "试验温度", "取样数量", "取样说明"]

_lock = threading.Lock()


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def safe_name(s):
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(s))[:80] or "document"


def task_dir(tid):
    return os.path.join(TASKS, tid)


def task_path(tid):
    return os.path.join(task_dir(tid), "task.json")


def load_task(tid):
    p = task_path(tid)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save_task(t):
    d = task_dir(t["task_id"])
    os.makedirs(d, exist_ok=True)
    p = task_path(t["task_id"])
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(t, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def set_stage(tid, key, status, elapsed=None, error=None):
    with _lock:
        t = load_task(tid)
        if t is None:
            return
        st = t.setdefault("stages", {}).setdefault(key, {})
        st["status"] = status
        st["updated_at"] = now_iso()
        if status == "running":
            st["started_at"] = now_iso()
            st["start_ts"] = time.time()
        if status in ("done", "error"):
            st["finished_at"] = now_iso()
            if elapsed is not None:
                st["elapsed_s"] = round(elapsed, 1)
            if error:
                st["error"] = str(error)[:2000]
        t["updated_at"] = now_iso()
        save_task(t)


class StageError(Exception):
    def __init__(self, key, message, log=""):
        super().__init__(message)
        self.key = key
        self.message = message
        self.log = log


def _run_cmd(tid, key, args, timeout=3600, env=None):
    d = task_dir(tid)
    logdir = os.path.join(d, "logs")
    os.makedirs(logdir, exist_ok=True)
    logp = os.path.join(logdir, key + ".log")
    e = dict(os.environ)
    e["PYTHONUTF8"] = "1"
    if env:
        e.update(env)
    t0 = time.time()
    with open(logp, "w", encoding="utf-8") as lf:
        lf.write("CMD: %s\n\n" % " ".join(args))
        lf.flush()
        try:
            p = subprocess.run(args, capture_output=True, text=True, env=e, timeout=timeout)
        except subprocess.TimeoutExpired as ex:
            lf.write("TIMEOUT after %ss\n" % timeout)
            raise StageError(key, "超时（%ss）" % timeout, logp)
    elapsed = time.time() - t0
    with open(logp, "a", encoding="utf-8") as lf:
        lf.write("\n--- rc=%s elapsed=%.1fs ---\n" % (p.returncode, elapsed))
        lf.write((p.stdout or "")[-20000:])
        lf.write((p.stderr or "")[-20000:])
    if p.returncode != 0:
        raise StageError(key, "子进程失败 rc=%s（日志 %s）" % (p.returncode, logp), logp)
    return elapsed


def aggregate_result(tid):
    """S7：标准信息（S3）+ 各类别 12 字段记录（S6）→ 交付结构。"""
    d = task_dir(tid)
    cat_path = os.path.join(d, "s3", "categories.json")
    s3 = json.load(open(cat_path, encoding="utf-8")) if os.path.exists(cat_path) else {}
    std = s3.get("standard_info") or {}
    cats = list(s3.get("categories") or [])
    rec_root = os.path.join(d, "s6", "records")
    by_cat = {}
    if os.path.isdir(rec_root):
        for name in os.listdir(rec_root):
            rp = os.path.join(rec_root, name, "records.json")
            if not os.path.exists(rp):
                continue
            r = json.load(open(rp, encoding="utf-8"))
            by_cat[str(r.get("category") or name)] = r
    projects = {}
    for cat in cats:
        r = by_cat.get(cat) or {}
        rows = []
        for rec in r.get("records") or []:
            rows.append({f: str(rec.get(f) or "") for f in FIELDS})
        projects[cat] = rows
    # S3 有但 S6 无记录的类别（异常/0 记录）也在结果中保留空数组，便于对账
    for cat, r in by_cat.items():
        if cat not in projects:
            projects[cat] = [{f: str(rec.get(f) or "") for f in FIELDS}
                             for rec in (r.get("records") or [])]
    result = {
        "标准信息": {"标准名称": str(std.get("标准名称") or ""),
                     "标准编号": str(std.get("标准编号") or "")},
        "检测项目": projects,
    }
    out = os.path.join(d, "result.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    return result


def callback_notify(tid):
    with _lock:
        t = load_task(tid)
        if t is None:
            return
        payload = {"task_id": tid, "status": t.get("status"),
                   "times": {"total_s": (t.get("times") or {}).get("total_s"),
                             "started_at": (t.get("times") or {}).get("started_at"),
                             "finished_at": (t.get("times") or {}).get("finished_at")}}
        if not CALLBACK_URL:
            t["callback"] = {"status": "skipped_no_url"}
            save_task(t)
            return
        t["callback"] = {"status": "pending", "url": CALLBACK_URL}
        save_task(t)
    attempts = []
    for i in range(1, 4):
        try:
            req = urllib.request.Request(
                CALLBACK_URL, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=10) as resp:
                body = resp.read()[:500].decode("utf-8", "replace")
                attempts.append({"attempt": i, "code": resp.status, "body": body})
                break
        except Exception as e:
            attempts.append({"attempt": i, "error": str(e)[:300]})
            time.sleep(min(2 * i, 5))
    with _lock:
        t = load_task(tid)
        if t is not None:
            t["callback"] = {"status": "done" if attempts and "code" in attempts[-1] else "failed",
                             "url": CALLBACK_URL, "attempts": attempts}
            save_task(t)


def _ocr_cache_dir(sha256):
    return os.path.join(OCR_CACHE, sha256)


def ocr_cache_get(sha256, md_path, structured_path):
    if not sha256:
        return False
    d = _ocr_cache_dir(sha256)
    src_md = os.path.join(d, "markdown.md")
    src_struct = os.path.join(d, "structured.json")
    if not (os.path.exists(src_md) and os.path.exists(src_struct)):
        return False
    os.makedirs(os.path.dirname(md_path), exist_ok=True)
    shutil.copyfile(src_md, md_path)
    shutil.copyfile(src_struct, structured_path)
    return True


def ocr_cache_put(sha256, md_path, structured_path):
    if not sha256 or not (os.path.exists(md_path) and os.path.exists(structured_path)):
        return False
    d = _ocr_cache_dir(sha256)
    os.makedirs(d, exist_ok=True)
    tmp = d + ".tmp"
    os.makedirs(tmp, exist_ok=True)
    shutil.copyfile(md_path, os.path.join(tmp, "markdown.md"))
    shutil.copyfile(structured_path, os.path.join(tmp, "structured.json"))
    with open(os.path.join(tmp, "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"sha256": sha256, "created_at": now_iso()}, f, ensure_ascii=False)
    if os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)
    os.replace(tmp, d)
    return True


def run_pipeline(tid, pdf_path, doc_id):
    t = load_task(tid)
    t["status"] = "running"
    t["started_at"] = now_iso()
    t["start_ts"] = time.time()
    t["stages"] = {k: {"status": "pending"} for k in STAGES}
    save_task(t)
    d = task_dir(tid)
    md_dir = os.path.join(d, "md")
    md_path = os.path.join(md_dir, doc_id + ".md")
    chunks_dir = os.path.join(d, "index", "structure")
    chunks_path = os.path.join(chunks_dir, "structure_chunks.json")
    cat_path = os.path.join(d, "s3", "categories.json")
    ev_path = os.path.join(d, "s4", "ev", "package.json")
    plans_dir = os.path.join(d, "s5", "plans")
    records_dir = os.path.join(d, "s6", "records")
    structured_path = os.path.join(md_dir, doc_id + ".structured.json")
    s5_prompt = os.path.join(BASE, "fanout", "s5_chunk_plan_prompt.md")
    s5_method_prompt = os.path.join(BASE, "fanout", "s5_role_method_prompt.md")
    s5_sampling_prompt = os.path.join(BASE, "fanout", "s5_role_sampling_prompt.md")
    s5_support_prompt = os.path.join(BASE, "fanout", "s5_role_support_prompt.md")
    os.makedirs(md_dir, exist_ok=True)
    try:
        # S1 MinerU
        set_stage(tid, "S1_parse", "running")
        sha256 = str(t.get("sha256") or "")
        if not sha256:
            try:
                h = hashlib.sha256()
                with open(pdf_path, "rb") as f:
                    for chunk in iter(lambda: f.read(1024 * 1024), b""):
                        h.update(chunk)
                sha256 = h.hexdigest()
                t["sha256"] = sha256
                save_task(t)
            except Exception:
                sha256 = ""
        if ocr_cache_get(sha256, md_path, structured_path):
            set_stage(tid, "S1_parse", "done", 0)
            t = load_task(tid) or t
            t.setdefault("stages", {}).setdefault("S1_parse", {})["cache_hit"] = True
            t["ocr_cache"] = {"hit": True, "sha256": sha256}
            save_task(t)
        else:
            mineru_env = {"PATH": os.path.dirname(MINERU) + ":" + os.environ.get("PATH", "")}
            mineru_args = [MINERU, "parse", pdf_path, "--tier", "advanced", "--pages", "all",
                           "--wait", "1800", "-o", md_path]
            if os.environ.get("PIPELINE_MINERU_FORCE", "0") == "1":
                mineru_args.insert(-2, "--force")
            el = _run_cmd(tid, "S1_parse", mineru_args, timeout=3600, env=mineru_env)
            # S1b: export structured tables (table_body HTML) from MinerU doclib cache.
            el2 = _run_cmd(tid, "S1_parse",
                           [PY, os.path.join(BASE, "v2", "export_structured.py"),
                            "--pdf", pdf_path, "--out", structured_path,
                            "--md", md_path, "--tier", "advanced"], timeout=600)
            ocr_cache_put(sha256, md_path, structured_path)
            t = load_task(tid) or t
            t["ocr_cache"] = {"hit": False, "sha256": sha256}
            save_task(t)
            set_stage(tid, "S1_parse", "done", el + el2)
        # S2 结构感知分块索引（直接 OCR structured）
        set_stage(tid, "S2_index", "running")
        el = _run_cmd(tid, "S2_index",
                      [PY, os.path.join(STEPS, "build_structure_chunks_v2.py"),
                       "--structured", structured_path, "--out", chunks_dir,
                       "--doc-id", doc_id], timeout=900)
        set_stage(tid, "S2_index", "done", el)
        # S3 类别（读 chunk 索引）
        set_stage(tid, "S3_category", "running")
        el = _run_cmd(tid, "S3_category",
                      [PY, os.path.join(STEPS, "s3_direct_generic.py"),
                       "--chunks", chunks_path, "--out", cat_path, "--doc-id", doc_id], timeout=1200)
        set_stage(tid, "S3_category", "done", el)
        # S4 Agent 取证（读 chunk 索引）
        set_stage(tid, "S4_evidence", "running")
        el = _run_cmd(tid, "S4_evidence",
                      [PY, os.path.join(STEPS, "s4_structure_agent_v1.py"),
                       "--chunks", chunks_path, "--categories", cat_path,
                       "--out", ev_path, "--max-items", "16"], timeout=1800)
        set_stage(tid, "S4_evidence", "done", el)
        # S5 结构计划：路线 B 计划生成器 或 原 S5
        set_stage(tid, "S5_pack", "running")
        set_stage(tid, "S5_pack", "done", 0)
        set_stage(tid, "S5_plan", "running")
        t0 = time.time()
        if ROUTE_C_MODE or ROUTE_B_MODE:
            with open(cat_path, encoding="utf-8") as f:
                cats = json.load(f).get("categories") or []
            os.makedirs(plans_dir, exist_ok=True)
            run_root = os.path.join(d, "s5", "_runs")
            os.makedirs(run_root, exist_ok=True)

            def _plan_one(cat):
                cname = str(cat)
                safe = re.sub(r'[\\/:*?"<>|\s]+', "_", cname)
                run_dir = os.path.join(run_root, safe)
                os.makedirs(run_dir, exist_ok=True)
                if ROUTE_C_MODE:
                    argv = [PY, os.path.join(ROUTE_C_DIR, "route_c_pipeline.py"),
                            "--task", tid, "--category", cname,
                            "--out", run_dir, "--plans-only", "--workers", "1",
                            "--audit", os.path.join(run_dir, "route_c_audit.json")]
                    log_key = "S5_plan_C_" + safe
                else:
                    argv = [PY, os.path.join(ROUTE_B_DIR, "route_b_pipeline.py"),
                            "--task", tid, "--category", cname,
                            "--out", run_dir, "--plans-only", "--workers", "1"]
                    log_key = "S5_plan_" + safe
                _run_cmd(tid, log_key, argv, timeout=1800)
                src = os.path.join(run_dir, "plans", safe, "plan.json")
                if not os.path.exists(src):
                    raise StageError("S5_plan", "缺少类别计划: %s" % cname)
                dst_dir = os.path.join(plans_dir, cname)
                os.makedirs(dst_dir, exist_ok=True)
                shutil.copyfile(src, os.path.join(dst_dir, "plan.json"))
                return cname

            with ThreadPoolExecutor(max_workers=6) as ex:
                futures = [ex.submit(_plan_one, c) for c in cats]
                for fut in as_completed(futures):
                    fut.result()
            set_stage(tid, "S5_plan", "done", time.time() - t0)
        else:
            el = _run_cmd(tid, "S5_plan",
                          [PY, os.path.join(STEPS, "s5_plan_concurrent.py"),
                           "--package", ev_path, "--chunks", chunks_path,
                           "--out", plans_dir, "--prompt-file", s5_prompt,
                           "--workers", "6",
                           "--special-config", os.path.join(BASE, "fanout", "s5_category_special.json")], timeout=3600)
            set_stage(tid, "S5_plan", "done", el)
        # S6 仍使用正式执行器
        set_stage(tid, "S6_execute", "running")
        el = _run_cmd(tid, "S6_execute",
                      [PY, os.path.join(STEPS, "s6_execute_chunks_v1.py"),
                       "--plans-dir", plans_dir, "--chunks", chunks_path,
                       "--out", records_dir, "--categories", cat_path], timeout=900)
        set_stage(tid, "S6_execute", "done", el)
        # S7 聚合
        set_stage(tid, "S7_aggregate", "running")
        t0 = time.time()
        result = aggregate_result(tid)
        set_stage(tid, "S7_aggregate", "done", time.time() - t0)
        # 完成
        with _lock:
            t = load_task(tid)
            t["status"] = "done"
            t["finished_at"] = now_iso()
            total = round(time.time() - t["start_ts"], 1)
            t["times"] = {"started_at": t.get("started_at"), "finished_at": t["finished_at"],
                          "total_s": total}
            t["result_path"] = os.path.join(d, "result.json")
            t["categories"] = list(result.get("检测项目", {}).keys())
            save_task(t)
        callback_notify(tid)
    except StageError as e:
        with _lock:
            t = load_task(tid)
            t["status"] = "failed"
            t["error"] = "%s: %s" % (e.key, e.message)
            t["log"] = e.log
            t["finished_at"] = now_iso()
            t["times"] = {"started_at": t.get("started_at"), "finished_at": t["finished_at"],
                          "total_s": round(time.time() - t.get("start_ts", time.time()), 1)}
            save_task(t)
        set_stage(tid, e.key, "error", error=e.message)
        callback_notify(tid)
    except Exception as e:  # noqa
        with _lock:
            t = load_task(tid)
            t["status"] = "failed"
            t["error"] = "unexpected: %s" % str(e)[:1000]
            t["finished_at"] = now_iso()
            t["times"] = {"started_at": t.get("started_at"), "finished_at": t["finished_at"],
                          "total_s": round(time.time() - t.get("start_ts", time.time()), 1)}
            save_task(t)
        callback_notify(tid)


def status_doc(tid):
    t = load_task(tid)
    if t is None:
        return None
    return {
        "task_id": t.get("task_id"),
        "status": t.get("status"),
        "doc_id": t.get("doc_id"),
        "filename": t.get("filename"),
        "created_at": t.get("created_at"),
        "updated_at": t.get("updated_at"),
        "stages": t.get("stages") or {},
        "times": t.get("times") or {},
        "error": t.get("error"),
        "log": t.get("log"),
        "callback": t.get("callback"),
        "categories": t.get("categories"),
    }


def parse_multipart(ctype, body):
    """极简 multipart 解析：返回 [(filename, data)]。"""
    msg = BytesParser(policy=default).parsebytes(
        b"Content-Type: " + ctype.encode("utf-8", "replace") + b"\r\n\r\n" + body)
    out = []
    if msg.is_multipart():
        for part in msg.iter_parts():
            fn = part.get_filename()
            data = part.get_payload(decode=True)
            if fn and data:
                out.append((os.path.basename(fn), data))
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = "DocParsePipeline/1.0"

    def _send(self, code, obj, ctype="application/json; charset=utf-8"):
        data = obj if isinstance(obj, (bytes, bytearray)) else json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def _path(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        return u.path.rstrip("/") or "/", q

    def do_GET(self):
        path, q = self._path()
        if path == "/health":
            return self._send(200, {"ok": True, "service": "doc-parse-pipeline", "time": now_iso()})
        m = re.match(r"^/tasks/([^/]+)/status$", path)
        tid = None
        if m:
            tid = m.group(1)
        elif path in ("/status", "/task/status"):
            tid = (q.get("task_id") or [None])[0]
        if tid:
            doc = status_doc(tid)
            if doc is None:
                return self._send(404, {"ok": False, "error": "task_not_found", "task_id": tid})
            return self._send(200, doc)
        m = re.match(r"^/tasks/([^/]+)/result$", path)
        if m:
            tid = m.group(1)
        elif path in ("/result", "/task/result"):
            tid = (q.get("task_id") or [None])[0]
        if tid:
            t = load_task(tid)
            if t is None:
                return self._send(404, {"ok": False, "error": "task_not_found", "task_id": tid})
            if t.get("status") != "done":
                return self._send(202, {"ok": False, "status": t.get("status"),
                                        "error": t.get("error"), "task_id": tid})
            rp = t.get("result_path")
            if not rp or not os.path.exists(rp):
                return self._send(500, {"ok": False, "error": "result_missing", "task_id": tid})
            with open(rp, encoding="utf-8") as f:
                return self._send(200, json.load(f))
        m = re.match(r"^/tasks/([^/]+)/ocr$", path)
        if m:
            tid = m.group(1)
            t = load_task(tid)
            if t is None:
                return self._send(404, {"ok": False, "error": "task_not_found", "task_id": tid})
            doc_id = str(t.get("doc_id") or "")
            md_path = os.path.join(task_dir(tid), "md", doc_id + ".md")
            if not os.path.exists(md_path):
                return self._send(404, {"ok": False, "error": "ocr_missing", "task_id": tid})
            with open(md_path, encoding="utf-8") as f:
                markdown = f.read()
            pages = []
            matches = list(re.finditer(r"<!--\s*page\s+(\d+)\s+of\s+\d+\s*-->", markdown, re.I))
            if matches:
                for i, mt in enumerate(matches):
                    start = mt.end()
                    end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown)
                    pages.append({"page_no": int(mt.group(1)), "width": 0, "height": 0,
                                  "dpi": 0, "markdown": markdown[start:end].strip(),
                                  "image_key": None, "layout_key": None})
            else:
                pages.append({"page_no": 1, "width": 0, "height": 0, "dpi": 0,
                              "markdown": markdown.strip(), "image_key": None, "layout_key": None})

            def _flat_text(value):
                if isinstance(value, str):
                    return value
                if isinstance(value, list):
                    return " ".join(_flat_text(x) for x in value if x is not None)
                if isinstance(value, dict):
                    if value.get("type") == "text" and value.get("content"):
                        return _flat_text(value.get("content"))
                    return _flat_text(value.get("content") or value.get("text") or "")
                return ""

            layout = []
            structured_path = os.path.join(task_dir(tid), "md", doc_id + ".structured.json")
            if os.path.exists(structured_path):
                try:
                    with open(structured_path, encoding="utf-8") as f:
                        structured = json.load(f)
                    for page in structured.get("pages") or []:
                        pno = int(page.get("page_idx", 0)) + 1
                        for bi, block in enumerate(page.get("blocks") or []):
                            bbox = block.get("bbox")
                            if not (isinstance(bbox, list) and len(bbox) >= 4):
                                continue
                            try:
                                coords = [float(x) for x in bbox[:4]]
                            except Exception:
                                continue
                            layout.append({
                                "block_id": "p%d-b%d" % (pno, bi),
                                "page_no": pno,
                                "type": str(block.get("type") or "unknown"),
                                "bbox": coords,
                                "text": _flat_text(block.get("content")),
                            })
                except Exception:
                    layout = []
            return self._send(200, {"document_id": tid, "backend": "mineru",
                                     "pages": pages, "markdown": markdown, "tables": [],
                                     "layout": layout, "warnings": [], "quality": 1.0})
        return self._send(404, {"ok": False, "error": "not_found", "path": path})

    def do_POST(self):
        path, q = self._path()
        if path in ("/upload", "/api/upload"):
            return self._handle_upload()
        return self._send(404, {"ok": False, "error": "not_found", "path": path})

    def _handle_upload(self):
        ctype = self.headers.get("Content-Type", "")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except Exception:
            length = 0
        body = self.rfile.read(length) if length else b""
        files = parse_multipart(ctype, body) if "multipart/form-data" in ctype.lower() else []
        if not files:
            return self._send(400, {"ok": False, "error": "no_file",
                                    "hint": "使用 multipart/form-data，字段名 file"})
        fname, data = files[0]
        if len(data) == 0:
            return self._send(400, {"ok": False, "error": "empty_file"})
        tid = uuid.uuid4().hex[:16]
        doc_id = safe_name(os.path.splitext(fname)[0])[:60] + "-" + tid[:6]
        d = task_dir(tid)
        src_dir = os.path.join(d, "source")
        os.makedirs(src_dir, exist_ok=True)
        pdf_path = os.path.join(src_dir, fname)
        with open(pdf_path, "wb") as f:
            f.write(data)
        sha256 = hashlib.sha256(data).hexdigest()
        task = {
            "task_id": tid, "doc_id": doc_id, "filename": fname, "sha256": sha256,
            "source_path": pdf_path, "size_bytes": len(data),
            "status": "queued", "created_at": now_iso(), "updated_at": now_iso(),
            "stages": {k: {"status": "pending"} for k in STAGES},
            "times": {}, "callback": {},
        }
        save_task(task)
        th = threading.Thread(target=run_pipeline, args=(tid, pdf_path, doc_id), daemon=True)
        th.start()
        return self._send(200, {"task_id": tid, "doc_id": doc_id, "status": "queued",
                                "filename": fname, "size_bytes": len(data)})

    def log_message(self, fmt, *args):
        print("[%s] %s" % (now_iso(), fmt % args), flush=True)


def main():
    os.makedirs(TASKS, exist_ok=True)
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print("pipeline service listening on :%d | tasks=%s | callback=%r"
          % (PORT, TASKS, CALLBACK_URL), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
