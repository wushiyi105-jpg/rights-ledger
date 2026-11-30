"""Application use cases for the rights archive and release checks."""

from __future__ import annotations

from typing import Any

from rights_ledger.adapters import db
from rights_ledger.domain.exports import export_bundle
from rights_ledger.iface.config import PRODUCT


def dashboard(plan_id: str | None = None) -> dict[str, Any]:
    return db.dashboard_data(plan_id)


def asset_list() -> list[dict[str, Any]]:
    return db.list_assets()


def asset_detail(asset_id: str) -> dict[str, Any]:
    return db.get_asset(asset_id)


def evidence_detail(evidence_id: str) -> dict[str, Any]:
    return db.get_evidence(evidence_id)


def checks(limit: int = 30) -> list[dict[str, Any]]:
    return db.list_checks(limit)


def check_detail(check_id: str) -> dict[str, Any]:
    return db.get_check(check_id)


def make_check(plan_id: str) -> str:
    return db.create_check(plan_id)


def export_files(check_id: str) -> tuple[dict[str, Any], dict[str, bytes]]:
    snapshot = db.get_check(check_id)["snapshot"]
    return snapshot, export_bundle(snapshot)


def draft_values(payload: dict[str, Any]) -> dict[str, Any]:
    fields = payload.get("fields") or {}
    channels = fields.get("channels") or ""
    if isinstance(channels, list):
        channels = ",".join(str(item) for item in channels)
    channel_list = [part.strip() for part in str(channels).replace("，", ",").split(",") if part.strip()]
    kind = str(fields.get("kind") or "").strip()
    if kind not in PRODUCT["asset_kinds"]:
        kind = "图片"
    return {
        "name": str(fields.get("name") or ""),
        "kind": kind,
        "source_note": str(fields.get("source_note") or ""),
        "thumb": "assets/cover-blank.svg",
        "evidence_title": str(fields.get("evidence_title") or ""),
        "document_version": str(fields.get("document_version") or ""),
        "page": str(fields.get("page") or ""),
        "quote": str(fields.get("quote") or ""),
        "full_text": str(fields.get("full_text") or fields.get("quote") or ""),
        "expiry": str(fields.get("expiry") or ""),
        "channels": channels,
        "selected_channels": channel_list,
        "credit": str(fields.get("credit") or ""),
        "territory": str(fields.get("territory") or "中国大陆"),
        "restrictions": str(fields.get("restrictions") or ""),
        "ambiguity_note": str(fields.get("ambiguity_note") or ""),
        "term_status": "needs_review",
        "evidence_status": "needs_review",
    }


__all__ = [
    "asset_detail",
    "asset_list",
    "check_detail",
    "checks",
    "dashboard",
    "draft_values",
    "evidence_detail",
    "export_files",
    "make_check",
]
