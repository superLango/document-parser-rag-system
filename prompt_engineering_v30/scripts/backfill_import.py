# -*- coding: utf-8 -*-
"""Backfill corpus results into v20 DB + object store (run inside orchestration container).

Usage (inside container, workdir /app):
  python /tmp/bf/backfill_import.py /tmp/bf/bundle
"""
import asyncio
import hashlib
import json
import os
import sys
import uuid
from datetime import UTC, datetime

sys.path.insert(0, "/app")

from services.orchestration.config import settings  # noqa: E402
from services.orchestration.db import SessionLocal  # noqa: E402
from services.orchestration.models import (  # noqa: E402
    Artifact, Document, DocumentVersion, Run, RunConfigSnapshot, RunEvent, RunStage,
)
from services.orchestration.workflow import set_store  # noqa: E402
from services.shared.storage import build_store  # noqa: E402

STAGES = ["S1_MINERU", "S2_INDEX", "S3_CATEGORY", "S4_EVIDENCE",
          "S5_PACK", "S5_PLAN", "S6_EXECUTE", "S7_AGGREGATE"]
NS = uuid.UUID("6f6c2a1e-4b7d-4c1a-9d2e-8b9c0d1e2f3a")


def now():
    return datetime.now(UTC)


async def put_json(store, key, obj):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    await store.put_bytes(key, data, "application/json")
    return data


async def main(bundle):
    store = build_store(settings.storage_config())
    await store.ensure_ready()
    set_store(store)
    n_doc = n_run = n_skip = 0
    for name in sorted(os.listdir(bundle)):
        d = os.path.join(bundle, name)
        meta_p = os.path.join(d, "meta.json")
        final_p = os.path.join(d, "final_records.json")
        pdf_p = os.path.join(d, "input.pdf")
        if not (os.path.exists(meta_p) and os.path.exists(final_p) and os.path.exists(pdf_p)):
            continue
        meta = json.load(open(meta_p, encoding="utf-8"))
        rows = json.load(open(final_p, encoding="utf-8"))
        sha, filename = meta["sha256"], meta["filename"]
        run_id = uuid.uuid5(NS, "backfill:" + sha).hex
        async with SessionLocal() as s:
            if await s.get(Run, run_id) is not None:
                n_skip += 1
                continue
            doc = (await s.execute(
                Document.__table__.select().where(Document.sha256 == sha))).first()
            if doc is None:
                doc_id = uuid.uuid4().hex
                storage_key = "documents/%s/%s" % (doc_id, filename)
                await store.put_bytes(storage_key, open(pdf_p, "rb").read(), "application/pdf")
                s.add(Document(id=doc_id, filename=filename, content_type="application/pdf",
                               size=os.path.getsize(pdf_p), sha256=sha, storage_key=storage_key,
                               status="uploaded", created_at=now()))
                s.add(DocumentVersion(id=uuid.uuid4().hex, document_id=doc_id, version=1,
                                      storage_key=storage_key, sha256=sha, created_at=now()))
                n_doc += 1
            else:
                doc_id = doc.id
            await s.flush()

            cats = {}
            for r in rows:
                cat = r.get("类别") or "未分类"
                row = {k: v for k, v in r.items() if not k.startswith("_") and k != "类别"}
                cats.setdefault(cat, []).append(row)
            result = {
                "标准信息": {"标准名称": os.path.splitext(filename)[0], "标准编号": ""},
                "检测项目": cats,
                "timing": {"total_sec": 0},
                "quality": {"assertions": [], "degradations": [], "provenance_coverage": 1.0},
            }
            flat = []
            for cat, rs in cats.items():
                for i, row in enumerate(rs):
                    cond = {k: row.get(k) for k in ("工序名称", "工艺名称", "项目大类") if row.get(k)}
                    flat.append({"record_id": "%s-%d" % (cat, i), "table_id": "", "block_id": "",
                                 "page_no": 0, "row_index": i, "recipe_id": "v2",
                                 "recipe_version": "v2", "profile": "backfill",
                                 "grade": row.get("材料牌号") or "", "conditions": cond,
                                 "properties": row})
            result_key = "runs/%s/v2_result.json" % run_id
            records_key = "runs/%s/records.json" % run_id
            rb = await put_json(store, result_key, result)
            pb = await put_json(store, records_key, {"schema_version": "records.v1", "records": flat})

            ts = now()
            s.add(Run(id=run_id, document_id=doc_id, document_version=1,
                      status="STRUCTURED_READY", stage="S7_AGGREGATE", progress=100,
                      trace_id=uuid.uuid4().hex, recipe_channel="v2", engine_version="v2",
                      result_key=result_key, created_at=ts, started_at=ts, finished_at=ts))
            await s.flush()
            s.add(RunConfigSnapshot(run_id=run_id, profile_id="", profile_version="",
                                    digest="", snapshot="{}", pipeline_task_id="backfill",
                                    created_at=ts))
            for st in STAGES:
                s.add(RunStage(id=uuid.uuid4().hex, run_id=run_id, stage=st, status="done",
                               input_refs={}, output_refs={}, metrics={},
                               started_at=ts, finished_at=ts, duration_ms=0))
            s.add(RunEvent(id=uuid.uuid4().hex, run_id=run_id, sequence=1, type="run.created",
                           stage="RECEIVED", status="created",
                           payload={"engine": "v2", "backfill": True}, occurred_at=ts))
            s.add(RunEvent(id=uuid.uuid4().hex, run_id=run_id, sequence=2, type="run.completed",
                           stage="S7_AGGREGATE", status="completed",
                           payload={"records": len(flat)}, occurred_at=ts))
            s.add(Artifact(id=uuid.uuid4().hex, run_id=run_id, role="v2_result",
                           storage_key=result_key, sha256=hashlib.sha256(rb).hexdigest(),
                           bytes=len(rb), created_at=ts))
            s.add(Artifact(id=uuid.uuid4().hex, run_id=run_id, role="records",
                           storage_key=records_key, sha256=hashlib.sha256(pb).hexdigest(),
                           bytes=len(pb), created_at=ts))
            await s.commit()
            n_run += 1
            if n_run % 10 == 0:
                print("imported", n_run, flush=True)
    print(json.dumps({"documents_created": n_doc, "runs_created": n_run, "skipped": n_skip},
                     ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/bf/bundle"))
