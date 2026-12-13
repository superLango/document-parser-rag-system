"""V2 结果投影：平台 V2RunResult / 旧一站式 categories。"""

from __future__ import annotations

from typing import Any

DISPLAY_COLUMNS = [
    "项目名称",
    "材料牌号",
    "标准要求",
    "单位",
    "试验方法",
    "试验温度",
    "位置",
    "方向",
    "尺寸厚度",
    "试样状态",
    "取样数量",
    "取样说明",
    "锻件类型",
]

# V2 12 字段 → 平台 13 列
_FIELD_MAP = {
    "项目名称": "项目名称",
    "材料牌号": "材料牌号",
    "标准要求": "标准要求",
    "单位": "单位",
    "试验方法": "试验方法",
    "试验温度": "试验温度",
    "取样位置": "位置",
    "取样方向": "方向",
    "尺寸厚度": "尺寸厚度",
    "试样状态": "试样状态",
    "取样数量": "取样数量",
    "取样说明": "取样说明",
}


def normalize_record(record: dict[str, Any]) -> dict[str, str]:
    row = {col: "" for col in DISPLAY_COLUMNS}
    for src, dst in _FIELD_MAP.items():
        value = record.get(src)
        if value in (None, ""):
            continue
        row[dst] = str(value).strip()
    # pass through dedicated fields (e.g. heat-treatment 12 fields)
    for key, value in record.items():
        if key in row or key in _FIELD_MAP:
            continue
        if value in (None, ""):
            continue
        row[key] = str(value).strip()
    return row


def _quality(result: dict[str, Any]) -> dict[str, Any]:
    q = result.get("quality") or {}
    return {
        "assertions": q.get("assertions") or [],
        "degradations": q.get("degradations") or [],
        "provenance_coverage": q.get("provenance_coverage", 1.0),
    }


def project_v2_result(
    result: dict[str, Any], run_id: str = "", profile_id: str = ""
) -> dict[str, Any]:
    standard = result.get("标准信息") or result.get("standard_info") or {}
    projects = result.get("检测项目") or result.get("categories") or {}
    categories: list[dict[str, Any]] = []
    total = 0
    if isinstance(projects, dict):
        for feature, rows in projects.items():
            records = [normalize_record(r) for r in (rows or []) if isinstance(r, dict)]
            total += len(records)
            categories.append(
                {
                    "feature": feature,
                    "records": records,
                    "rejected": [],
                    "missing_fields": [],
                    "hit_count": len(records),
                    "quality": {"assertions": 0, "degradations": 0},
                }
            )
    timing = result.get("timing") or {}
    overall = _quality(result)
    # 顶层断言/降级挂到 quality；同时按 category 统计
    if overall["assertions"] or overall["degradations"]:
        cat_assert = result.get("category_quality") or {}
        for cat in categories:
            stat = cat_assert.get(cat["feature"]) or {}
            cat["quality"] = {
                "assertions": int(stat.get("assertions") or 0),
                "degradations": int(stat.get("degradations") or 0),
            }
    return {
        "run_id": run_id,
        "standard_info": {
            "标准名称": str(standard.get("标准名称") or standard.get("name") or ""),
            "标准编号": str(standard.get("标准编号") or standard.get("code") or ""),
        },
        "categories": categories,
        "summary": {
            "total_records": total,
            "kept_categories": len([c for c in categories if c["records"]]),
        },
        "timing": {"total_sec": timing.get("total_sec") or result.get("total_sec") or 0},
        "version": int(result.get("version") or 1),
        "profile_id": profile_id or result.get("profile_id") or "",
        "profile": result.get("profile") or {},
        "profile_digest": result.get("profile_digest") or "",
        "quality": overall,
    }


def project_legacy_result(
    result: dict[str, Any], schema_template_id: str, schema_name: str
) -> list[dict[str, Any]]:
    """V2 结果 → 一站式旧契约的 categories。"""
    v2 = project_v2_result(result)
    categories: list[dict[str, Any]] = [
        {
            "feature": "标准信息",
            "records": [v2["standard_info"]],
            "rejected": [],
            "missing_fields": [],
            "hit_count": 1 if any(v2["standard_info"].values()) else 0,
        }
    ]
    for cat in v2["categories"]:
        categories.append(
            {
                "feature": cat["feature"],
                "records": cat["records"],
                "rejected": cat.get("rejected") or [],
                "missing_fields": cat.get("missing_fields") or [],
                "hit_count": cat["hit_count"],
            }
        )
    return categories
