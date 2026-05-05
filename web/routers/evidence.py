"""Evidence bundle browsing endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from src.evidence_card_store import (
    delete_evidence_bundle,
    list_evidence_bundles,
    load_evidence_bundle,
)

router = APIRouter()


@router.get("/evidence")
async def list_evidence_endpoint() -> dict:
    bundles = list_evidence_bundles()
    return {"bundles": bundles}


@router.get("/evidence/{bundle_id}")
async def get_evidence(bundle_id: str) -> dict:
    bundle = load_evidence_bundle(bundle_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="bundle not found")
    return bundle


@router.delete("/evidence/{bundle_id}")
async def delete_evidence_endpoint(bundle_id: str) -> dict:
    ok = delete_evidence_bundle(bundle_id)
    if not ok:
        raise HTTPException(status_code=404, detail="bundle not found")
    return {"deleted": True}
