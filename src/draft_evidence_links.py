"""Draft-to-evidence association layer.

Maintains links between draft paragraphs and evidence cards,
along with adoption status and user notes.

Data lives in a single JSON file at the workspace level:
    {workspace}/.papercraft/draft_evidence_links.json
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from src.config import CFG

ADOPTION_STATUSES = ("pending", "adopted", "rejected")
AdoptionStatus = Literal["pending", "adopted", "rejected"]


def _links_path() -> Path:
    return CFG.paths.links_path


def _load() -> dict[str, Any]:
    path = _links_path()
    if not path.exists():
        return {"version": 1, "updated_at": "", "paragraphs": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def _save(data: dict[str, Any]) -> None:
    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    path = _links_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _make_link_id() -> str:
    return uuid.uuid4().hex[:8]


def _paragraph_key(draft_path: str, paragraph_ref: str) -> str:
    return f"{draft_path}::{paragraph_ref}"


# ── Public API ────────────────────────────────────────────────────────────────


def link_evidence(
    draft_path: str,
    paragraph_ref: str,
    bundle_id: str,
    card_id: str,
    *,
    adoption_status: AdoptionStatus = "pending",
    user_notes: str = "",
) -> dict[str, Any]:
    """Link an evidence card to a draft paragraph."""
    if adoption_status not in ADOPTION_STATUSES:
        raise ValueError(
            f"adoption_status must be one of {ADOPTION_STATUSES}, "
            f"got {adoption_status!r}"
        )

    data = _load()
    key = _paragraph_key(draft_path, paragraph_ref)
    para = data["paragraphs"].setdefault(key, {
        "draft_path": draft_path,
        "paragraph_ref": paragraph_ref,
        "evidence": [],
    })

    for existing in para["evidence"]:
        if existing["bundle_id"] == bundle_id and existing["card_id"] == card_id:
            return existing

    entry = {
        "link_id": _make_link_id(),
        "bundle_id": bundle_id,
        "card_id": card_id,
        "adoption_status": adoption_status,
        "user_notes": user_notes,
        "linked_at": datetime.now(timezone.utc).isoformat(),
    }
    para["evidence"].append(entry)
    _save(data)
    return entry


def update_adoption(
    link_id: str,
    status: AdoptionStatus,
    *,
    user_notes: str | None = None,
) -> dict[str, Any] | None:
    """Update the adoption status (and optionally notes) for a link."""
    if status not in ADOPTION_STATUSES:
        raise ValueError(
            f"status must be one of {ADOPTION_STATUSES}, got {status!r}"
        )

    data = _load()
    for para in data["paragraphs"].values():
        for entry in para["evidence"]:
            if entry["link_id"] == link_id:
                entry["adoption_status"] = status
                if user_notes is not None:
                    entry["user_notes"] = user_notes
                _save(data)
                return entry
    return None


def update_notes(link_id: str, user_notes: str) -> dict[str, Any] | None:
    """Update only the user notes for a link."""
    data = _load()
    for para in data["paragraphs"].values():
        for entry in para["evidence"]:
            if entry["link_id"] == link_id:
                entry["user_notes"] = user_notes
                _save(data)
                return entry
    return None


def unlink_evidence(link_id: str) -> bool:
    """Remove a link by its ID. Cleans up empty paragraph entries."""
    data = _load()
    keys_to_remove: list[str] = []
    found = False
    for key, para in data["paragraphs"].items():
        before = len(para["evidence"])
        para["evidence"] = [
            e for e in para["evidence"] if e["link_id"] != link_id
        ]
        if len(para["evidence"]) < before:
            found = True
            if not para["evidence"]:
                keys_to_remove.append(key)
    if found:
        for k in keys_to_remove:
            data["paragraphs"].pop(k, None)
        _save(data)
    return found


def get_paragraph_links(
    draft_path: str,
    paragraph_ref: str,
) -> list[dict[str, Any]]:
    """Get all evidence links for a specific paragraph."""
    data = _load()
    key = _paragraph_key(draft_path, paragraph_ref)
    para = data["paragraphs"].get(key)
    return para["evidence"] if para else []


def get_draft_links(draft_path: str) -> dict[str, list[dict[str, Any]]]:
    """Get all evidence links for an entire draft, grouped by paragraph_ref."""
    data = _load()
    result: dict[str, list[dict[str, Any]]] = {}
    for key, para in data["paragraphs"].items():
        if para["draft_path"] == draft_path:
            result[para["paragraph_ref"]] = para["evidence"]
    return result


def get_adopted_cards() -> list[dict[str, Any]]:
    """Get all links with adoption_status == 'adopted', across all drafts."""
    data = _load()
    results: list[dict[str, Any]] = []
    for para in data["paragraphs"].values():
        for entry in para["evidence"]:
            if entry["adoption_status"] == "adopted":
                results.append({
                    **entry,
                    "draft_path": para["draft_path"],
                    "paragraph_ref": para["paragraph_ref"],
                })
    return results


def get_evidence_links(
    bundle_id: str,
    card_id: str,
) -> list[dict[str, Any]]:
    """Find all paragraphs linked to a specific evidence card."""
    data = _load()
    results: list[dict[str, Any]] = []
    for para in data["paragraphs"].values():
        for entry in para["evidence"]:
            if entry["bundle_id"] == bundle_id and entry["card_id"] == card_id:
                results.append({
                    **entry,
                    "draft_path": para["draft_path"],
                    "paragraph_ref": para["paragraph_ref"],
                })
    return results
