"""In-memory ingest job 状态表。"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections import deque
from typing import Any

_TERMINAL_TTL = 1800  # 30 分钟


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}

    def create(self) -> str:
        job_id = str(uuid.uuid4())
        now = time.time()
        self._jobs[job_id] = {
            "status": "pending",
            "queue": asyncio.Queue(maxsize=200),
            "events_log": deque(maxlen=200),
            "created_at": now,
            "updated_at": now,
            "terminal_at": None,
            "error": None,
            "result": None,
        }
        return job_id

    def get(self, job_id: str) -> dict[str, Any] | None:
        return self._jobs.get(job_id)

    def update_status(self, job_id: str, status: str) -> None:
        job = self._jobs.get(job_id)
        if job is None:
            return
        job["status"] = status
        job["updated_at"] = time.time()
        if status in ("done", "error"):
            job["terminal_at"] = time.time()

    def push_event(self, job_id: str, event: dict) -> None:
        """线程安全地向队列推送事件（从 worker 线程调用时需配合 call_soon_threadsafe）。"""
        job = self._jobs.get(job_id)
        if job is None:
            return
        job["events_log"].append(event)
        q: asyncio.Queue = job["queue"]
        try:
            q.put_nowait(event)
        except asyncio.QueueFull:
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass

    def purge_stale(self) -> None:
        now = time.time()
        stale = [
            jid
            for jid, job in self._jobs.items()
            if job["terminal_at"] is not None and now - job["terminal_at"] > _TERMINAL_TTL
        ]
        for jid in stale:
            del self._jobs[jid]


job_store = JobStore()
