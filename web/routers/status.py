"""GET /api/status — 返回模型加载状态。"""

from __future__ import annotations

from fastapi import APIRouter

from web.routers.terminal import pty_manager
from web.services.query_service import get_load_status

router = APIRouter()


@router.get("/status")
def status() -> dict:
    """返回 { state: idle|loading|ready|error, message: str }。"""
    payload = get_load_status()
    payload["terminal"] = pty_manager.status_snapshot()
    return payload
