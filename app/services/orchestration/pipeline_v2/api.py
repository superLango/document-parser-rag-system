"""V2 配置与结果 API（orchestration 内部接口，经 gateway 转发到 /v1）。"""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..db import SessionLocal
from ..models import (
    Artifact,
    ExtractionProfile,
    Run,
    RunConfigSnapshot,
    SpecialRequirement,
    VocabCategory,
    VocabItem,
    VocabMethod,
)
from ..workflow import get_store
from .projection import project_v2_result
from .seed import profile_stats

router = APIRouter(prefix="/internal")


def _iso(value) -> str | None:
    return value.isoformat() if value else None


async def _profile_out(session, profile: ExtractionProfile) -> dict[str, Any]:
    stats = await profile_stats(session, profile.id)
    return {
        "id": profile.id,
        "name": profile.name,
        "version": profile.version,
        "status": profile.status,
        "created_at": _iso(profile.created_at),
        "note": profile.note,
        "vocab_stats": {
            "categories": stats["categories"],
            "items": stats["items"],
            "methods": stats["methods"],
        },
        "requirements_stats": stats["requirements"],
    }


@router.get("/extraction-profiles")
async def list_extraction_profiles(status: str = Query(default="")) -> dict[str, Any]:
    async with SessionLocal() as session:
        stmt = select(ExtractionProfile).order_by(ExtractionProfile.created_at.desc())
        if status:
            stmt = stmt.where(ExtractionProfile.status == status)
        profiles = list((await session.execute(stmt)).scalars())
        items = [await _profile_out(session, p) for p in profiles]
    return {"items": items, "total": len(items)}


@router.get("/extraction-profiles/{profile_id}")
async def get_extraction_profile(profile_id: str) -> dict[str, Any]:
    async with SessionLocal() as session:
        profile = await session.get(ExtractionProfile, profile_id)
        if profile is None:
            raise HTTPException(status_code=404, detail="profile not found")
        return await _profile_out(session, profile)


@router.get("/extraction-profiles/{profile_id}/vocab")
async def get_vocab(
    profile_id: str,
    type: str = Query(default="category"),
    q: str = Query(default=""),
    limit: int = Query(default=500, ge=1, le=5000),
) -> dict[str, Any]:
    async with SessionLocal() as session:
        if await session.get(ExtractionProfile, profile_id) is None:
            raise HTTPException(status_code=404, detail="profile not found")
        keyword = q.strip().lower()
        entries: list[dict[str, Any]] = []
        total = 0
        if type == "category":
            rows = (
                await session.execute(
                    select(VocabCategory)
                    .where(VocabCategory.profile_id == profile_id)
                    .order_by(VocabCategory.category)
                )
            ).scalars()
            for row in rows:
                aliases = json.loads(row.aliases or "[]")
                if keyword and keyword not in row.category.lower() and not any(
                    keyword in str(a).lower() for a in aliases
                ):
                    continue
                entries.append(
                    {
                        "category": row.category,
                        "canonical_name": row.canonical_name,
                        "family": row.family,
                        "aliases": aliases,
                        "fields": json.loads(row.fields or "{}"),
                    }
                )
        elif type == "item":
            rows = (
                await session.execute(
                    select(VocabItem)
                    .where(VocabItem.profile_id == profile_id)
                    .order_by(VocabItem.category, VocabItem.item)
                )
            ).scalars()
            for row in rows:
                aliases = json.loads(row.aliases or "[]")
                if keyword and keyword not in row.item.lower() and not any(
                    keyword in str(a).lower() for a in aliases
                ):
                    continue
                entries.append(
                    {
                        "category": row.category,
                        "categories": json.loads(getattr(row, "categories", "[]") or "[]"),
                        "item": row.item,
                        "aliases": aliases,
                        "unit": row.unit,
                    }
                )
        elif type == "method":
            rows = (
                await session.execute(
                    select(VocabMethod)
                    .where(VocabMethod.profile_id == profile_id)
                    .order_by(VocabMethod.method)
                )
            ).scalars()
            for row in rows:
                aliases = json.loads(row.aliases or "[]")
                if keyword and keyword not in row.method.lower() and not any(
                    keyword in str(a).lower() for a in aliases
                ):
                    continue
                entries.append(
                    {
                        "method": row.method,
                        "aliases": aliases,
                        "categories": json.loads(getattr(row, "categories", "[]") or "[]"),
                    }
                )
        else:
            raise HTTPException(status_code=400, detail="type must be category|item|method")
    total = len(entries)
    return {"entries": entries[:limit], "total": total}


@router.get("/extraction-profiles/{profile_id}/requirements")
async def get_requirements(
    profile_id: str, type: str = Query(default="evidence")
) -> dict[str, Any]:
    async with SessionLocal() as session:
        if await session.get(ExtractionProfile, profile_id) is None:
            raise HTTPException(status_code=404, detail="profile not found")
        stage = "cross_standard" if type == "cross" else type
        rows = (
            await session.execute(
                select(SpecialRequirement)
                .where(
                    SpecialRequirement.profile_id == profile_id,
                    SpecialRequirement.stage == stage,
                )
                .order_by(SpecialRequirement.category, SpecialRequirement.rule_id)
            )
        ).scalars()
        entries = [
            {
                "id": row.id,
                "rule_id": row.rule_id,
                "category": row.category,
                "stage": row.stage,
                "kind": row.kind,
                "severity": row.severity,
                "text": row.text,
                "enabled": row.enabled,
            }
            for row in rows
        ]
    return {"entries": entries, "total": len(entries)}


class RequirementEntry(BaseModel):
    rule_id: str = ""
    category: str = ""
    stage: str = "evidence"
    kind: str = "text"
    severity: str = "warn"
    text: str = ""
    enabled: bool = True


class RequirementsIn(BaseModel):
    entries: list[RequirementEntry] = Field(default_factory=list)


@router.put("/extraction-profiles/{profile_id}/requirements")
async def put_requirements(profile_id: str, payload: RequirementsIn) -> dict[str, Any]:
    from sqlalchemy import delete

    async with SessionLocal() as session:
        if await session.get(ExtractionProfile, profile_id) is None:
            raise HTTPException(status_code=404, detail="profile not found")
        stages = {e.stage for e in payload.entries} or {"evidence"}
        await session.execute(
            delete(SpecialRequirement).where(
                SpecialRequirement.profile_id == profile_id,
                SpecialRequirement.stage.in_(stages),
            )
        )
        for entry in payload.entries:
            session.add(
                SpecialRequirement(
                    id=uuid.uuid4().hex,
                    profile_id=profile_id,
                    category=entry.category,
                    stage=entry.stage,
                    rule_id=entry.rule_id or uuid.uuid4().hex[:8],
                    kind=entry.kind,
                    severity=entry.severity,
                    text=entry.text,
                    enabled=entry.enabled,
                )
            )
        await session.commit()
    return {"updated": len(payload.entries), "stages": sorted(stages)}


class VocabIn(BaseModel):
    type: str = "item"
    entries: list[dict[str, Any]] = Field(default_factory=list)


@router.put("/extraction-profiles/{profile_id}/vocab")
async def put_vocab(profile_id: str, payload: VocabIn) -> dict[str, Any]:
    """整类替换词表（category/item/method），供 Web 词表页编辑保存。"""
    from sqlalchemy import delete

    import hashlib

    from .seed import profile_snapshot

    type_ = str(payload.type or "item")
    if type_ not in ("category", "item", "method"):
        raise HTTPException(status_code=400, detail="type must be category|item|method")
    async with SessionLocal() as session:
        profile = await session.get(ExtractionProfile, profile_id)
        if profile is None:
            raise HTTPException(status_code=404, detail="profile not found")
        model = {"category": VocabCategory, "item": VocabItem, "method": VocabMethod}[type_]
        await session.execute(
            delete(model).where(model.profile_id == profile_id)
        )
        for entry in payload.entries:
            entry = dict(entry or {})
            if type_ == "category":
                cat = str(entry.get("category") or entry.get("canonical_name") or "").strip()
                if not cat:
                    continue
                session.add(
                    VocabCategory(
                        profile_id=profile_id,
                        category=cat,
                        canonical_name=str(entry.get("canonical_name") or cat),
                        family=str(entry.get("family") or ""),
                        aliases=json.dumps(entry.get("aliases") or [], ensure_ascii=False),
                        fields=json.dumps(entry.get("fields") or {}, ensure_ascii=False),
                        enabled=bool(entry.get("enabled", True)),
                    )
                )
            elif type_ == "item":
                item = str(entry.get("item") or entry.get("name") or "").strip()
                if not item:
                    continue
                categories = entry.get("categories") or []
                if not categories and entry.get("category"):
                    categories = [str(entry.get("category"))]
                session.add(
                    VocabItem(
                        profile_id=profile_id,
                        item=item,
                        category=(str(categories[0]) if categories else ""),
                        categories=json.dumps(categories, ensure_ascii=False),
                        unit=str(entry.get("unit") or ""),
                        aliases=json.dumps(entry.get("aliases") or [], ensure_ascii=False),
                        enabled=bool(entry.get("enabled", True)),
                    )
                )
            else:
                method = str(entry.get("method") or entry.get("name") or "").strip()
                if not method:
                    continue
                session.add(
                    VocabMethod(
                        profile_id=profile_id,
                        method=method,
                        aliases=json.dumps(entry.get("aliases") or [], ensure_ascii=False),
                        categories=json.dumps(entry.get("categories") or [], ensure_ascii=False),
                        enabled=bool(entry.get("enabled", True)),
                    )
                )
        # 更新 profile.digest，便于 run 追溯"哪一版配置"
        snap = await profile_snapshot(session, profile_id)
        profile.digest = hashlib.sha256(
            json.dumps(snap, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        await session.commit()
        return {"updated": len(payload.entries), "type": type_,
                "digest": profile.digest}


async def load_v2_result(run_id: str) -> dict[str, Any] | None:
    async with SessionLocal() as session:
        artifact = (
            await session.execute(
                select(Artifact).where(
                    Artifact.run_id == run_id, Artifact.role == "v2_result"
                )
            )
        ).scalars().first()
        if artifact is None:
            return None
        data = await get_store().get_bytes(artifact.storage_key)
        return json.loads(data.decode("utf-8"))


@router.get("/runs/{run_id}/v2-result")
async def get_v2_result(run_id: str) -> dict[str, Any]:
    async with SessionLocal() as session:
        run = await session.get(Run, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="run not found")
        snapshot = await session.get(RunConfigSnapshot, run_id)
        profile_id = snapshot.profile_id if snapshot else ""
    result = await load_v2_result(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="v2 result not ready")
    projected = project_v2_result(result, run_id=run_id, profile_id=profile_id)
    # pipeline 结果未带耗时时，用平台 run 起止时间补齐
    if not projected.get("timing", {}).get("total_sec") and run.started_at and run.finished_at:
        projected["timing"] = {
            "total_sec": round((run.finished_at - run.started_at).total_seconds(), 2)
        }
    return projected


@router.get("/runs/{run_id}/quality")
async def get_quality(run_id: str) -> dict[str, Any]:
    result = await load_v2_result(run_id)
    if result is None:
        raise HTTPException(status_code=404, detail="v2 result not ready")
    projected = project_v2_result(result, run_id=run_id)
    quality = projected.get("quality") or {}
    return {
        "assertions": quality.get("assertions") or [],
        "degradations": quality.get("degradations") or [],
        "provenance_coverage": quality.get("provenance_coverage", 1.0),
        "categories": [
            {
                "feature": c["feature"],
                "hit_count": c["hit_count"],
                "quality": c.get("quality"),
            }
            for c in projected["categories"]
        ],
    }


class V30VocabIn(BaseModel):
    type: str = "item"
    entries: list[dict[str, Any]] = Field(default_factory=list)


class V30RequirementIn(BaseModel):
    stage: str = "plan"
    category: str = ""
    value: dict[str, Any] = Field(default_factory=dict)


@router.get("/v30/vocab")
async def v30_vocab(
    type: str = Query(default="category"),
    q: str = Query(default=""),
    limit: int = Query(default=2000, ge=1, le=5000),
) -> dict[str, Any]:
    from .v30_config import get_vocab as v30_get

    data = v30_get(type, q, limit)
    return {"entries": data["items"], "total": data["total"]}


@router.put("/v30/vocab")
async def v30_put_vocab(payload: V30VocabIn) -> dict[str, Any]:
    from .v30_config import put_vocab as v30_put

    return v30_put(payload.type, payload.entries)


@router.get("/v30/requirements")
async def v30_requirements(
    stage: str = Query(default="plan"), category: str = Query(default="")
) -> dict[str, Any]:
    from .v30_config import get_requirements as v30_get

    return v30_get(stage, category)


@router.put("/v30/requirements")
async def v30_put_requirements(payload: V30RequirementIn) -> dict[str, Any]:
    from .v30_config import put_requirements as v30_put

    return v30_put(payload.stage, payload.category, payload.value)
