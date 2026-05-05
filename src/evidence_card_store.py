"""Persist evidence-card bundles into the current workspace."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from typing import Any

from src.config import CFG


_SAFE_TOKEN_RE = re.compile(r"[^A-Za-z0-9_-]+")


def _safe_token(value: str, fallback: str) -> str:
    token = _SAFE_TOKEN_RE.sub("_", (value or "").strip()).strip("_")
    return token[:48] if token else fallback


def save_evidence_cards(
    cards: list[dict[str, Any]],
    *,
    question: str,
    mode: str,
    paper_id: str | None = None,
    answer: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Save evidence cards for a query turn and return bundle metadata."""
    if not cards:
        return None

    evidence_dir = CFG.paths.evidence_dir
    evidence_dir.mkdir(parents=True, exist_ok=True)

    generated_at = datetime.now(timezone.utc)
    timestamp = generated_at.strftime("%Y%m%dT%H%M%SZ")
    mode_token = _safe_token(mode, "query")
    paper_token = _safe_token(paper_id or "all", "all")
    bundle_id = f"{timestamp}_{mode_token}_{paper_token}_{uuid4().hex[:8]}"
    bundle_path = evidence_dir / f"{bundle_id}.json"

    payload = {
        "bundle_id": bundle_id,
        "generated_at": generated_at.isoformat(),
        "workspace_root": str(CFG.paths.workspace_root),
        "mode": mode,
        "paper_id": paper_id or "",
        "question": question,
        "card_count": len(cards),
        "cards": cards,
        "answer": {
            "answer": (answer or {}).get("answer"),
            "citations": (answer or {}).get("citations", []),
        } if answer else None,
    }
    bundle_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {
        "bundle_id": bundle_id,
        "path": str(bundle_path),
        "card_count": len(cards),
    }


# ── Read API ─────────────────────────────────────────────────────────────────


def list_evidence_bundles() -> list[dict[str, Any]]:
    """List all evidence bundles with summary metadata (no full cards)."""
    evidence_dir = CFG.paths.evidence_dir
    if not evidence_dir.exists():
        return []

    bundles: list[dict[str, Any]] = []
    for path in sorted(evidence_dir.glob("*.json"), reverse=True):
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            bundles.append({
                "bundle_id": d.get("bundle_id", path.stem),
                "generated_at": d.get("generated_at", ""),
                "mode": d.get("mode", ""),
                "paper_id": d.get("paper_id", ""),
                "question": d.get("question", ""),
                "card_count": d.get("card_count", 0),
            })
        except (json.JSONDecodeError, KeyError):
            continue
    return bundles


def load_evidence_bundle(bundle_id: str) -> dict[str, Any] | None:
    """Load a full evidence bundle by ID."""
    path = CFG.paths.evidence_dir / f"{bundle_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def delete_evidence_bundle(bundle_id: str) -> bool:
    """Delete an evidence bundle by ID."""
    path = CFG.paths.evidence_dir / f"{bundle_id}.json"
    if not path.exists():
        return False
    path.unlink()
    return True
