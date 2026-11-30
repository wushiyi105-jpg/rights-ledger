"""Pure release-rights checks.

The module only compares already-confirmed terms with a release plan. It does
not read files, call a model, or know about HTTP. Ambiguous or unsupported
conditions deliberately produce ``review`` instead of guessing.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Iterable

CHANNELS = ("web", "social", "print", "email")
CHANNEL_LABELS = {
    "web": "官网",
    "social": "社交媒体",
    "print": "印刷物料",
    "email": "邮件",
}
STATUS_LABELS = {
    "ok": "符合已录条件",
    "exceeded": "超出",
    "review": "待核实",
    "unplanned": "未排",
}
STATUS_SYMBOLS = {"ok": "✓", "exceeded": "超", "review": "?", "unplanned": "—"}
STATUS_TONES = {"ok": "good", "exceeded": "bad", "review": "warn", "unplanned": "muted"}


def parse_date(value: Any) -> date | None:
    """Parse an ISO date or the first ten characters of an ISO timestamp."""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError as exc:
        raise ValueError(f"日期无法解析：{text}") from exc


def _channels(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        raw: Iterable[Any] = value.split(",")
    else:
        raw = value
    return tuple(str(item).strip() for item in raw if str(item).strip())


def evaluate(term: dict[str, Any] | None, channel: str, release_date: date) -> tuple[str, str]:
    """Return ``(status, reason)`` for one planned asset/channel cell."""
    if channel not in CHANNEL_LABELS:
        return "review", f"未知渠道「{channel}」，请先核对计划"
    if term is None:
        return "review", "未登记权利条件，不能判断本次发布"
    if str(term.get("status") or "") != "confirmed":
        return "review", "条款待人工确认，暂不能作为发布依据"
    if not str(term.get("evidence_id") or "").strip():
        return "review", "缺少授权证据，请先登记原件和页码"
    if str(term.get("evidence_status") or "") != "confirmed":
        return "review", "授权证据仍待核实，请打开原件核对"
    allowed = _channels(term.get("allowed_channels"))
    if not allowed:
        return "review", "未登记授权渠道，不能判断本次发布"
    if str(term.get("ambiguity_note") or "").strip():
        return "review", f"条款存在模糊范围：{str(term['ambiguity_note']).strip()}"
    if not str(term.get("credit") or "").strip():
        return "review", "缺署名要求，发布前必须补齐"

    reasons: list[str] = []
    try:
        expiry = parse_date(term.get("expiry"))
    except ValueError as exc:
        return "review", str(exc)
    if expiry is not None and expiry < release_date:
        reasons.append(f"授权已于 {expiry.isoformat()} 到期")
    if channel not in allowed:
        allowed_text = "、".join(CHANNEL_LABELS.get(item, item) for item in allowed)
        reasons.append(f"未授权「{CHANNEL_LABELS[channel]}」渠道（已录：{allowed_text}）")
    if reasons:
        return "exceeded", "；".join(reasons)
    return "ok", "期限、渠道与署名均符合已录条件"


def build_matrix(
    assets: list[dict[str, Any]],
    terms_by_asset: dict[str, dict[str, Any]],
    items: list[dict[str, Any]],
    release_date: date,
) -> list[dict[str, Any]]:
    """Build all asset/channel cells, including cells not in the current plan."""
    planned = {(str(item["asset_id"]), str(item["channel"])): item for item in items}
    cells: list[dict[str, Any]] = []
    for asset in sorted(assets, key=lambda row: str(row["id"])):
        term = terms_by_asset.get(str(asset["id"]))
        for channel in CHANNELS:
            item = planned.get((str(asset["id"]), channel))
            if item is None:
                status, reason = "unplanned", "本次计划未排此渠道"
                placement = ""
            else:
                status, reason = evaluate(term, channel, release_date)
                placement = str(item.get("placement") or "")
            cells.append(
                {
                    "asset_id": str(asset["id"]),
                    "asset_name": str(asset["name"]),
                    "asset_kind": str(asset.get("kind") or ""),
                    "thumb": str(asset.get("thumb") or ""),
                    "channel": channel,
                    "channel_label": CHANNEL_LABELS[channel],
                    "planned": item is not None,
                    "placement": placement,
                    "status": status,
                    "status_label": STATUS_LABELS[status],
                    "status_symbol": STATUS_SYMBOLS[status],
                    "tone": STATUS_TONES[status],
                    "reason": reason,
                    "evidence_id": str((term or {}).get("evidence_id") or ""),
                    "evidence_title": str((term or {}).get("evidence_title") or ""),
                    "document_version": str((term or {}).get("document_version") or ""),
                    "page": str((term or {}).get("page") or ""),
                    "expiry": str((term or {}).get("expiry") or ""),
                    "allowed_channels": list(_channels((term or {}).get("allowed_channels"))),
                    "credit": str((term or {}).get("credit") or ""),
                }
            )
    return cells


def count_cells(cells: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"planned": 0, "ok": 0, "exceeded": 0, "review": 0, "unplanned": 0}
    for cell in cells:
        if cell.get("planned"):
            counts["planned"] += 1
        status = str(cell.get("status") or "unplanned")
        if status in counts:
            counts[status] += 1
    return counts


def summary_for(counts: dict[str, int]) -> str:
    return (
        f"{counts['planned']} 项计划：{counts['ok']} 项符合已录条件，"
        f"{counts['exceeded']} 项超出，{counts['review']} 项待核实，"
        f"{counts['unplanned']} 格未排。"
    )


def rows_by_asset(assets: list[dict[str, Any]], cells: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group the flat matrix into rows that templates can render directly."""
    by_asset: dict[str, list[dict[str, Any]]] = {str(asset["id"]): [] for asset in assets}
    for cell in cells:
        by_asset.setdefault(str(cell["asset_id"]), []).append(cell)
    rows: list[dict[str, Any]] = []
    for asset in sorted(assets, key=lambda row: str(row["id"])):
        rows.append({"asset": asset, "cells": by_asset.get(str(asset["id"]), [])})
    return rows


__all__ = [
    "CHANNELS",
    "CHANNEL_LABELS",
    "STATUS_LABELS",
    "STATUS_SYMBOLS",
    "STATUS_TONES",
    "build_matrix",
    "count_cells",
    "evaluate",
    "parse_date",
    "rows_by_asset",
    "summary_for",
]
