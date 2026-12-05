"""V2 pipeline HTTP 客户端（模型服务器 :18080）。"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from ..config import settings

logger = logging.getLogger(__name__)


class PipelineError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class PipelineClient:
    """封装 V2 pipeline 服务的 3 个接口。"""

    def __init__(self, base_url: str | None = None, timeout: float | None = None) -> None:
        self.base_url = (base_url or settings.pipeline_url).rstrip("/")
        self.timeout = timeout or settings.pipeline_upload_timeout

    async def upload(
        self, filename: str, data: bytes, profile: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        files = {"file": (filename, data, "application/pdf")}
        form = {}
        if profile:
            import json

            form["profile"] = json.dumps(profile, ensure_ascii=False)
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/upload", files=files, data=form
                )
        except httpx.HTTPError as exc:
            raise PipelineError("PIPELINE_UNAVAILABLE", f"pipeline 不可用: {exc}") from exc
        if resp.status_code != 200:
            raise PipelineError(
                "PIPELINE_UPLOAD_FAILED",
                f"pipeline 上传失败 HTTP {resp.status_code}: {resp.text[:300]}",
            )
        payload = resp.json()
        task_id = str(payload.get("task_id") or "")
        if not task_id:
            raise PipelineError("PIPELINE_BAD_RESPONSE", "pipeline 未返回 task_id")
        return payload

    async def status(self, task_id: str) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.get(f"{self.base_url}/tasks/{task_id}/status")
        except httpx.HTTPError as exc:
            raise PipelineError("PIPELINE_UNAVAILABLE", f"pipeline 状态查询失败: {exc}") from exc
        if resp.status_code == 404:
            raise PipelineError("PIPELINE_TASK_NOT_FOUND", f"pipeline 任务不存在: {task_id}")
        if resp.status_code != 200:
            raise PipelineError(
                "PIPELINE_STATUS_FAILED",
                f"pipeline 状态失败 HTTP {resp.status_code}: {resp.text[:300]}",
            )
        return resp.json()

    async def result(self, task_id: str) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                resp = await client.get(f"{self.base_url}/tasks/{task_id}/result")
        except httpx.HTTPError as exc:
            raise PipelineError("PIPELINE_UNAVAILABLE", f"pipeline 结果查询失败: {exc}") from exc
        if resp.status_code == 202:
            raise PipelineError("PIPELINE_NOT_READY", "pipeline 结果尚未就绪")
        if resp.status_code != 200:
            raise PipelineError(
                "PIPELINE_RESULT_FAILED",
                f"pipeline 结果失败 HTTP {resp.status_code}: {resp.text[:300]}",
            )
        return resp.json()

    async def ocr(self, task_id: str) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                resp = await client.get(f"{self.base_url}/tasks/{task_id}/ocr")
        except httpx.HTTPError as exc:
            raise PipelineError("PIPELINE_OCR_FAILED", f"pipeline OCR 查询失败: {exc}") from exc
        if resp.status_code != 200:
            raise PipelineError(
                "PIPELINE_OCR_NOT_READY",
                f"pipeline OCR 未就绪 HTTP {resp.status_code}",
            )
        return resp.json()

