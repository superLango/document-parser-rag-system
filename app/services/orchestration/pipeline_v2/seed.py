"""V2 配置种子：词表 / 类别字段 / 特殊要求（取证段、计划段）导入平台 DB。

数据来源（随仓库打包）：
- data/v2_profile/paike_vocab.json           类别 / 项目 / 方法词表（含别名）
- data/v2_profile/paike_category_fields.json 类别 → 字段配置（12 字段 + look_for）
- data/v2_profile/category_special_requirements.json 类别特殊要求
  （V1 平铺文本，导入时按关键词初步打标为 evidence/plan，待人工校对）
"""

from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path

from sqlalchemy import func, select

from ..models import (
    ExtractionProfile,
    SpecialRequirement,
    VocabCategory,
    VocabItem,
    VocabMethod,
)

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "v2_profile"
DEFAULT_PROFILE_NAME = "默认配置(paike)"
DEFAULT_PROFILE_VERSION = "1.0.0"

# 计划段（S5）关键词：这些词出现时规则更像"计划/记录形态"约束，其余进取证段（S4）。
_PLAN_HINTS = (
    "项目名称",
    "材料牌号",
    "标准要求",
    "单位",
    "记录",
    "字段",
    "去重",
    "合并",
    "拆分",
    "一条",
    "多条",
    "条件字段",
    "试验条件",
    "不得进入",
)


def classify_stage(text: str) -> str:
    return "plan" if any(hint in text for hint in _PLAN_HINTS) else "evidence"


def _load(name: str) -> dict:
    path = DATA_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))


async def ensure_seed_profile(session) -> ExtractionProfile:
    """幂等：不存在默认配置时，以当前 V2 流程配置重建一套完整 Profile。"""
    found = await session.execute(
        select(ExtractionProfile).where(
            ExtractionProfile.name == DEFAULT_PROFILE_NAME,
            ExtractionProfile.version == DEFAULT_PROFILE_VERSION,
        )
    )
    profile = found.scalars().first()
    if profile is not None:
        return profile

    vocab = _load("paike_vocab.json")
    fields = _load("paike_category_fields.json")
    requirements = _load("category_special_requirements.json")
    s5_cfg = _load("s5_config_v3.json")

    profile = ExtractionProfile(
        id=uuid.uuid4().hex,
        name=DEFAULT_PROFILE_NAME,
        version=DEFAULT_PROFILE_VERSION,
        status="stable",
        digest="",
        source_files=json.dumps(
            {
                "vocab": "paike_vocab.json",
                "fields": "paike_category_fields.json",
                "requirements": "category_special_requirements.json",
                "s5_config": "s5_config_v3.json",
            },
            ensure_ascii=False,
        ),
        note="以当前 V2 解析流程配置重建（类别/项目/方法多类别归属；字段含 S5 类别配置；特殊要求取当前 S4 取证段配置）",
    )
    session.add(profile)
    await _rebuild_profile_rows(
        session, profile.id, vocab, fields, requirements, s5_cfg
    )
    await _refresh_profile_digest(session, profile)
    await session.commit()
    logger.info("seeded extraction profile %s (%s)", profile.id, DEFAULT_PROFILE_NAME)
    return profile


def _category_item_codes(vocab: dict) -> dict[str, list[str]]:
    return {
        str(name): list((meta or {}).get("item_codes") or [])
        for name, meta in (vocab.get("categories") or {}).items()
    }


async def _rebuild_profile_rows(session, profile_id: str, vocab: dict, fields: dict,
                                requirements: dict, s5_cfg: dict) -> None:
    """删除并重建 profile 的词表/字段/特殊要求（以当前 V2 配置为准）。"""
    from sqlalchemy import delete

    await session.execute(delete(VocabCategory).where(VocabCategory.profile_id == profile_id))
    await session.execute(delete(VocabItem).where(VocabItem.profile_id == profile_id))
    await session.execute(delete(VocabMethod).where(VocabMethod.profile_id == profile_id))
    await session.execute(
        delete(SpecialRequirement).where(SpecialRequirement.profile_id == profile_id)
    )

    cats = vocab.get("categories") or {}
    items_meta = vocab.get("items") or {}
    methods_meta = vocab.get("methods") or {}
    s5_categories = (s5_cfg or {}).get("categories") or {}

    # 类别：字段 = 当前 fields + S5 类别配置（以当前流程为准）
    for name, meta in cats.items():
        fm = fields.get(name) or {}
        session.add(
            VocabCategory(
                profile_id=profile_id,
                category=name,
                canonical_name=name,
                family=str(meta.get("family") or ""),
                aliases=json.dumps(meta.get("aliases") or [], ensure_ascii=False),
                fields=json.dumps(
                    {
                        "fields": fm.get("fields") or [],
                        "look_for": fm.get("look_for") or [],
                        "schema": fm.get("schema"),
                        "s5": s5_categories.get(name) or {},
                    },
                    ensure_ascii=False,
                ),
                enabled=True,
            )
        )

    # 项目：按类别 item_codes 建立多类别归属（同一 item 一条记录，categories 列表）
    item_cats: dict[str, set[str]] = {}
    item_aliases: dict[str, list[str]] = {}
    item_unit: dict[str, str] = {}
    for cat, codes in _category_item_codes(vocab).items():
        for code in codes:
            meta = items_meta.get(code) or {}
            name = str(meta.get("name") or "").strip()
            if not name:
                continue
            item_cats.setdefault(name, set()).add(cat)
            aliases = [str(a).strip() for a in (meta.get("aliases") or []) if str(a).strip()]
            merged = item_aliases.setdefault(name, [])
            for a in aliases:
                if a not in merged:
                    merged.append(a)
            if not item_unit.get(name):
                item_unit[name] = str(meta.get("unit") or "")
    for name, cats_set in sorted(item_cats.items()):
        ordered = [c for c in cats if c in cats_set]
        session.add(
            VocabItem(
                profile_id=profile_id,
                item=name,
                category=ordered[0] if ordered else "",
                categories=json.dumps(ordered, ensure_ascii=False),
                unit=item_unit.get(name) or "",
                aliases=json.dumps(item_aliases.get(name) or [], ensure_ascii=False),
                enabled=True,
            )
        )

    # 方法：按类别 method_codes 建立多类别归属（同一 method 一条记录，categories 列表）
    method_cats: dict[str, set[str]] = {}
    method_aliases: dict[str, list[str]] = {}
    for cat, meta in cats.items():
        for code in (meta.get("method_codes") or []):
            m = methods_meta.get(code) or {}
            name = str(m.get("name") or "").strip()
            if not name:
                continue
            method_cats.setdefault(name, set()).add(cat)
            merged = method_aliases.setdefault(name, [])
            for a in [str(x).strip() for x in (m.get("aliases") or []) if str(x).strip()]:
                if a not in merged:
                    merged.append(a)
    for name, cats_set in sorted(method_cats.items()):
        ordered = [c for c in cats if c in cats_set]
        session.add(
            VocabMethod(
                profile_id=profile_id,
                method=name,
                aliases=json.dumps(method_aliases.get(name) or [], ensure_ascii=False),
                categories=json.dumps(ordered, ensure_ascii=False),
                enabled=True,
            )
        )

    # 特殊要求：当前流程 S4 使用 category_special_requirements.json（取证段）；
    # 计划段/共享段当前流程无内置配置 → 不凭空生成（用户可在平台显式添加）。
    for category, texts in (requirements or {}).items():
        for idx, text in enumerate(texts or []):
            session.add(
                SpecialRequirement(
                    profile_id=profile_id,
                    category=str(category),
                    stage="evidence",
                    rule_id=f"v2-{idx:03d}",
                    kind="text",
                    severity="warn",
                    text=str(text),
                    enabled=True,
                )
            )


async def _refresh_profile_digest(session, profile: ExtractionProfile) -> None:
    import hashlib

    snap = await profile_snapshot(session, profile.id)
    profile.digest = hashlib.sha256(
        json.dumps(snap, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


async def profile_snapshot(session, profile_id: str) -> dict:
    """生成可传给 pipeline 的配置快照（词表 + 字段 + 两段式特殊要求）。"""
    profile = await session.get(ExtractionProfile, profile_id)
    if profile is None:
        return {}
    cats = (
        await session.execute(
            select(VocabCategory).where(VocabCategory.profile_id == profile_id)
        )
    ).scalars()
    items = (
        await session.execute(select(VocabItem).where(VocabItem.profile_id == profile_id))
    ).scalars()
    methods = (
        await session.execute(
            select(VocabMethod).where(VocabMethod.profile_id == profile_id)
        )
    ).scalars()
    reqs = (
        await session.execute(
            select(SpecialRequirement).where(
                SpecialRequirement.profile_id == profile_id,
                SpecialRequirement.enabled.is_(True),
            )
        )
    ).scalars()
    requirements: dict[str, dict[str, list[dict]]] = {}
    for req in reqs:
        requirements.setdefault(req.category, {}).setdefault(req.stage, []).append(
            {
                "rule_id": req.rule_id,
                "kind": req.kind,
                "severity": req.severity,
                "text": req.text,
            }
        )
    return {
        "profile": {
            "id": profile.id,
            "name": profile.name,
            "version": profile.version,
        },
        "categories": {
            c.category: {
                "canonical_name": c.canonical_name,
                "family": c.family,
                "aliases": json.loads(c.aliases or "[]"),
                "fields": json.loads(c.fields or "{}"),
            }
            for c in cats
        },
        "items": {
            i.item: {
                "category": i.category,
                "categories": json.loads(getattr(i, "categories", "[]") or "[]"),
                "unit": i.unit,
                "aliases": json.loads(i.aliases or "[]"),
            }
            for i in items
        },
        "methods": {
            m.method: {
                "aliases": json.loads(m.aliases or "[]"),
                "categories": json.loads(getattr(m, "categories", "[]") or "[]"),
            }
            for m in methods
        },
        "requirements": requirements,
    }


async def profile_stats(session, profile_id: str) -> dict:
    async def count(model, *where):
        stmt = select(func.count()).select_from(model).where(model.profile_id == profile_id, *where)
        return int((await session.execute(stmt)).scalar() or 0)

    stages = {}
    for stage in ("evidence", "plan", "shared", "cross_standard"):
        stages[stage] = await count(
            SpecialRequirement, SpecialRequirement.stage == stage
        )
    return {
        "categories": await count(VocabCategory),
        "items": await count(VocabItem),
        "methods": await count(VocabMethod),
        "requirements": stages,
    }
