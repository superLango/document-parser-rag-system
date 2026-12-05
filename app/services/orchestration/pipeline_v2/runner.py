"""V2 run 生命周期：上传 → 轮询 S1..S7 → 结果落产物。"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select

from ..config import settings
from ..db import SessionLocal
from ..models import (
    Artifact,
    Document,
    Run,
    RunConfigSnapshot,
    RunEvent,
    RunStage,
)
from ..workflow import get_store
from .client import PipelineClient, PipelineError
from .projection import project_v2_result
from .seed import profile_snapshot

logger = logging.getLogger(__name__)

# pipeline stage key → 平台 RunStage.stage
STAGE_MAP = {
    "S1_parse": "S1_MINERU",
    "S2_index": "S2_INDEX",
    "S3_category": "S3_CATEGORY",
    "S4_evidence": "S4_EVIDENCE",
    "S5_pack": "S5_PACK",
    "S5_plan": "S5_PLAN",
    "S6_execute": "S6_EXECUTE",
    "S7_aggregate": "S7_AGGREGATE",
}
STAGE_ORDER = list(STAGE_MAP.values())
OCR_STAGES = {"S1_MINERU", "S2_INDEX", "S3_CATEGORY"}
EXTRACT_STAGES = {"S4_EVIDENCE", "S5_PACK", "S5_PLAN", "S6_EXECUTE", "S7_AGGREGATE"}


def _now() -> datetime:
    return datetime.now(UTC)


def _run_status_for(stages: dict[str, str], pipeline_status: str) -> tuple[str, str, int]:
    """返回 (run.status, run.stage, progress)。"""
    done = [name for name in STAGE_ORDER if stages.get(name) == "done"]
    running = [name for name in STAGE_ORDER if stages.get(name) == "running"]
    progress = int(round(len(done) / len(STAGE_ORDER) * 100))
    if pipeline_status == "failed":
        failed = [name for name in STAGE_ORDER if stages.get(name) == "error"]
        return "FAILED", (failed[0] if failed else "PIPELINE"), progress
    if pipeline_status == "done" or len(done) == len(STAGE_ORDER):
        return "STRUCTURED_READY", STAGE_ORDER[-1], 100
    current = running[0] if running else (done[-1] if done else STAGE_ORDER[0])
    if current in OCR_STAGES:
        ocr_status = "OCR_RUNNING" if progress < 40 else "OCR_DONE"
        return ocr_status, current, progress
    return "SANDBOX_RUNNING", current, progress


async def _upsert_stage(
    session,
    run_id: str,
    stage: str,
    status: str,
    elapsed_s: float | None = None,
) -> None:
    existing = (
        await session.execute(
            select(RunStage).where(RunStage.run_id == run_id, RunStage.stage == stage)
        )
    ).scalars().first()
    if existing is None:
        existing = RunStage(id=uuid.uuid4().hex, run_id=run_id, stage=stage)
        session.add(existing)
    if status in ("running", "done", "error"):
        if existing.started_at is None:
            existing.started_at = _now()
    existing.status = status
    if status in ("done", "error"):
        existing.finished_at = _now()
    if elapsed_s is not None:
        existing.duration_ms = int(elapsed_s * 1000)


async def _append_event(
    session, run: Run, type_: str, stage: str, status: str, payload: dict
) -> None:
    seq = int(
        (
            await session.execute(
                select(func.count()).select_from(RunEvent).where(RunEvent.run_id == run.id)
            )
        ).scalar()
        or 0
    )
    session.add(
        RunEvent(
            id=uuid.uuid4().hex,
            run_id=run.id,
            sequence=seq + 1,
            type=type_,
            stage=stage,
            status=status,
            payload=payload,
            occurred_at=_now(),
        )
    )


async def create_v2_run(document_id: str, profile_id: str = "") -> Run:
    """创建 v2 run（状态 RECEIVED），启动后台执行，返回 Run。"""
    async with SessionLocal() as session:
        document = await session.get(Document, document_id)
        if document is None:
            raise ValueError("document not found")
        if not profile_id:
            from ..models import ExtractionProfile
            from .seed import DEFAULT_PROFILE_NAME, DEFAULT_PROFILE_VERSION

            found = await session.execute(
                select(ExtractionProfile).where(
                    ExtractionProfile.name == DEFAULT_PROFILE_NAME,
                    ExtractionProfile.version == DEFAULT_PROFILE_VERSION,
                )
            )
            profile = found.scalars().first()
            profile_id = profile.id if profile else ""

        snapshot = await profile_snapshot(session, profile_id) if profile_id else {}
        run = Run(
            id=uuid.uuid4().hex,
            document_id=document_id,
            document_version=1,
            status="RECEIVED",
            stage="RECEIVED",
            progress=0,
            trace_id=uuid.uuid4().hex,
            recipe_channel="v2",
            engine_version="v2",
        )
        session.add(run)
        await session.flush()
        session.add(
            RunConfigSnapshot(
                run_id=run.id,
                profile_id=profile_id,
                profile_version=str((snapshot.get("profile") or {}).get("version") or ""),
                digest=hashlib.sha256(
                    json.dumps(snapshot, ensure_ascii=False, sort_keys=True).encode("utf-8")
                ).hexdigest(),
                snapshot=json.dumps(snapshot, ensure_ascii=False),
            )
        )
        await _append_event(
            session,
            run,
            "run.created",
            "RECEIVED",
            "created",
            {"document_id": document_id, "engine": "v2", "profile_id": profile_id},
        )
        await session.commit()
    asyncio.create_task(_execute_v2_run(run.id, profile_id))
    return run


async def _execute_v2_run(run_id: str, profile_id: str) -> None:
    client = PipelineClient()
    started = _now()
    task_id = ""
    try:
        async with SessionLocal() as session:
            run = await session.get(Run, run_id)
            if run is None:
                return
            document = await session.get(Document, run.document_id)
            if document is None:
                raise PipelineError("DOCUMENT_MISSING", "document not found")
            snapshot_row = await session.get(RunConfigSnapshot, run_id)
            snapshot = json.loads(snapshot_row.snapshot or "{}") if snapshot_row else {}
            snapshot_digest = snapshot_row.digest if snapshot_row else ""
            run.status = "OCR_RUNNING"
            run.stage = "S1_MINERU"
            run.progress = 1
            run.started_at = started
            await _upsert_stage(session, run_id, "S1_MINERU", "running")
            await _append_event(
                session, run, "run.stage.started", "S1_MINERU", "running", {"engine": "v2"}
            )
            await session.commit()
            store = get_store()
            data = await store.get_bytes(document.storage_key)
            filename = document.filename

        upload = await client.upload(filename, data, snapshot)
        task_id = str(upload.get("task_id"))
        async with SessionLocal() as session:
            row = await session.get(RunConfigSnapshot, run_id)
            if row is not None:
                row.pipeline_task_id = task_id
                await session.commit()

        deadline = started.timestamp() + settings.pipeline_max_wait_seconds
        final_status = ""
        while True:
            if datetime.now(UTC).timestamp() > deadline:
                raise PipelineError("PIPELINE_TIMEOUT", "V2 pipeline 执行超时")
            status_doc = await client.status(task_id)
            pipeline_status = str(status_doc.get("status") or "running")
            stages_doc = status_doc.get("stages") or {}
            stage_states: dict[str, str] = {}
            async with SessionLocal() as session:
                run = await session.get(Run, run_id)
                if run is None:
                    return
                for key, platform_stage in STAGE_MAP.items():
                    info = stages_doc.get(key) or {}
                    raw = str(info.get("status") or "pending")
                    stage_map = {
                        "pending": "pending",
                        "running": "running",
                        "done": "done",
                        "error": "error",
                    }
                    mapped = stage_map.get(raw, "pending")
                    stage_states[platform_stage] = mapped
                    await _upsert_stage(
                        session, run_id, platform_stage, mapped, info.get("elapsed_s")
                    )
                run.status, run.stage, run.progress = _run_status_for(stage_states, pipeline_status)
                await session.commit()
            final_status = pipeline_status
            if pipeline_status in ("done", "failed"):
                break
            await asyncio.sleep(settings.pipeline_poll_seconds)

        if final_status == "failed":
            async with SessionLocal() as session:
                run = await session.get(Run, run_id)
                status_doc = await client.status(task_id)
                run.status = "FAILED"
                run.error_code = str(status_doc.get("error") or "PIPELINE_FAILED")[:64]
                run.finished_at = _now()
                await _append_event(
                    session, run, "run.stage.failed", run.stage, "failed", {"error": run.error_code}
                )
                await session.commit()
            return

        # 完成：取结果 → 落 artifact
        result = await client.result(task_id)
        async with SessionLocal() as session:
            run = await session.get(Run, run_id)
            document = await session.get(Document, run.document_id)
        projection = project_v2_result(result, run_id=run_id, profile_id=profile_id)
        merged = dict(result)
        merged["quality"] = projection.get("quality")
        merged["profile_id"] = profile_id
        merged["profile"] = snapshot.get("profile") or {}
        merged["profile_digest"] = snapshot_digest
        data_bytes = json.dumps(merged, ensure_ascii=False).encode("utf-8")
        key = f"runs/{run_id}/v2_result.json"
        await get_store().put_bytes(key, data_bytes, "application/json")
        extra_artifacts = []
        try:
            ocr_payload = await client.ocr(task_id)
            ocr_bytes = json.dumps(ocr_payload, ensure_ascii=False).encode("utf-8")
            ocr_key = f"runs/{run_id}/ocr.json"
            await get_store().put_bytes(ocr_key, ocr_bytes, "application/json")
            extra_artifacts.append(("ocr", ocr_key, ocr_bytes))
        except Exception as exc:  # OCR is optional for legacy V2 pipelines
            logger.warning("v2 run %s ocr artifact skipped: %s", run_id, exc)
        flat_records = []
        for cat in projection.get("categories") or []:
            for idx, rec in enumerate(cat.get("records") or []):
                flat_records.append({
                    "record_id": f"{cat.get('feature')}-{idx}",
                    "table_id": "", "block_id": "", "page_no": 0, "row_index": idx,
                    "recipe_id": "v2", "recipe_version": "v2",
                    "profile": str((snapshot.get("profile") or {}).get("name") or ""),
                    "grade": rec.get("材料牌号") or rec.get("grade") or "",
                    "conditions": {}, "properties": rec,
                })
        records_payload = {"schema_version": "records.v1", "records": flat_records}
        records_bytes = json.dumps(records_payload, ensure_ascii=False).encode("utf-8")
        records_key = f"runs/{run_id}/records.json"
        await get_store().put_bytes(records_key, records_bytes, "application/json")
        extra_artifacts.append(("records", records_key, records_bytes))
        async with SessionLocal() as session:
            run = await session.get(Run, run_id)
            session.add(
                Artifact(
                    id=uuid.uuid4().hex,
                    run_id=run_id,
                    role="v2_result",
                    storage_key=key,
                    sha256=hashlib.sha256(data_bytes).hexdigest(),
                    bytes=len(data_bytes),
                )
            )
            for role, storage_key, payload_bytes in extra_artifacts:
                session.add(
                    Artifact(
                        id=uuid.uuid4().hex,
                        run_id=run_id,
                        role=role,
                        storage_key=storage_key,
                        sha256=hashlib.sha256(payload_bytes).hexdigest(),
                        bytes=len(payload_bytes),
                    )
                )
            run.status = "STRUCTURED_READY"
            run.stage = "S7_AGGREGATE"
            run.progress = 100
            run.result_key = key
            run.finished_at = _now()
            await _append_event(
                session,
                run,
                "run.completed",
                "S7_AGGREGATE",
                "completed",
                {
                    "engine": "v2",
                    "total_records": projection["summary"]["total_records"],
                },
            )
            await session.commit()
        logger.info("v2 run %s completed", run_id)
    except PipelineError as exc:
        logger.warning("v2 run %s failed: %s", run_id, exc.message)
        async with SessionLocal() as session:
            run = await session.get(Run, run_id)
            if run is not None:
                run.status = "FAILED"
                run.error_code = exc.code[:64]
                run.finished_at = _now()
                await _append_event(
                    session, run, "run.stage.failed", run.stage or "PIPELINE", "failed",
                    {"error": exc.code, "message": exc.message[:500], "task_id": task_id},
                )
                await session.commit()
    except Exception as exc:  # noqa: BLE001 - 后台任务必须兜底收敛状态
        logger.exception("v2 run %s crashed", run_id)
        async with SessionLocal() as session:
            run = await session.get(Run, run_id)
            if run is not None:
                run.status = "FAILED"
                run.error_code = "PIPELINE_INTERNAL"
                run.finished_at = _now()
                await _append_event(
                    session, run, "run.stage.failed", run.stage or "PIPELINE", "failed",
                    {"error": str(exc)[:500], "task_id": task_id},
                )
                await session.commit()
