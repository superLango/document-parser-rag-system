# -*- coding: utf-8 -*-
"""Refresh v2_result/records artifacts for already-backfilled runs."""
import asyncio
import hashlib
import json
import os
import sys
import uuid

sys.path.insert(0, "/app")

from services.orchestration.config import settings  # noqa: E402
from services.orchestration.db import SessionLocal  # noqa: E402
from services.orchestration.models import Artifact, Run  # noqa: E402
from services.shared.storage import build_store  # noqa: E402

NS = uuid.UUID("6f6c2a1e-4b7d-4c1a-9d2e-8b9c0d1e2f3a")


async def put_json(store, key, obj):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    await store.put_bytes(key, data, "application/json")
    return data


async def main(bundle):
    store = build_store(settings.storage_config())
    await store.ensure_ready()
    n_ok = n_skip = 0
    for name in sorted(os.listdir(bundle)):
        d = os.path.join(bundle, name)
        meta_p = os.path.join(d, "meta.json")
        final_p = os.path.join(d, "final_records.json")
        if not (os.path.exists(meta_p) and os.path.exists(final_p)):
            continue
        meta = json.load(open(meta_p, encoding="utf-8"))
        rows = json.load(open(final_p, encoding="utf-8"))
        sha = meta["sha256"]
        filename = meta["filename"]
        run_id = uuid.uuid5(NS, "backfill:" + sha).hex
        async with SessionLocal() as s:
            run = await s.get(Run, run_id)
            if run is None:
                n_skip += 1
                continue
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
            rb = await put_json(store, run.result_key or ("runs/%s/v2_result.json" % run_id), result)
            records_key = "runs/%s/records.json" % run_id
            pb = await put_json(store, records_key, {"schema_version": "records.v1", "records": flat})
            rows_a = (await s.execute(
                Artifact.__table__.select().where(Artifact.run_id == run_id))).fetchall()
            seen = set()
            for a in rows_a:
                if a.role == "v2_result":
                    await s.execute(Artifact.__table__.update().where(Artifact.id == a.id).values(
                        sha256=hashlib.sha256(rb).hexdigest(), bytes=len(rb)))
                    seen.add("v2_result")
                elif a.role == "records":
                    await s.execute(Artifact.__table__.update().where(Artifact.id == a.id).values(
                        sha256=hashlib.sha256(pb).hexdigest(), bytes=len(pb),
                        storage_key=records_key))
                    seen.add("records")
            for role, data, key in (("v2_result", rb, run.result_key), ("records", pb, records_key)):
                if role not in seen:
                    s.add(Artifact(id=uuid.uuid4().hex, run_id=run_id, role=role,
                                   storage_key=key, sha256=hashlib.sha256(data).hexdigest(),
                                   bytes=len(data)))
            await s.commit()
            n_ok += 1
            if n_ok % 10 == 0:
                print("updated", n_ok, flush=True)
    print(json.dumps({"updated": n_ok, "skipped": n_skip}, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/bf_bundle2"))
