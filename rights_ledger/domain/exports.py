"""Deterministic release-check exports and evidence pack."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from datetime import datetime
from typing import Any

CHECK_HEADERS = [
    "asset_id",
    "asset_name",
    "asset_kind",
    "channel",
    "channel_label",
    "planned",
    "status",
    "status_label",
    "reason",
    "placement",
    "evidence_id",
    "evidence_title",
    "document_version",
    "page",
    "expiry",
    "allowed_channels",
    "credit",
]
ASSET_HEADERS = [
    "asset_id",
    "asset_name",
    "kind",
    "source",
    "term_status",
    "license_start",
    "expiry",
    "allowed_channels",
    "credit",
    "territory",
    "restrictions",
    "ambiguity_note",
    "evidence_count",
    "revision",
]
EVIDENCE_HEADERS = [
    "asset_id",
    "asset_name",
    "evidence_id",
    "evidence_title",
    "document_version",
    "page",
    "quote",
    "sha256",
    "status",
    "original_filename",
]


def _csv(rows: list[dict[str, Any]], headers: list[str]) -> str:
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=headers, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return "\ufeff" + out.getvalue()


def check_csv(snapshot: dict[str, Any]) -> str:
    rows = []
    for cell in snapshot.get("cells", []):
        item = dict(cell)
        item["planned"] = "是" if item.get("planned") else "否"
        item["allowed_channels"] = "、".join(item.get("allowed_channels") or [])
        rows.append(item)
    return _csv(rows, CHECK_HEADERS)


def _md_cell(value: Any) -> str:
    return str(value if value not in (None, "") else "—").replace("|", "\\|").replace("\n", " ")


def check_markdown(snapshot: dict[str, Any]) -> str:
    plan = snapshot.get("plan", {})
    counts = snapshot.get("counts", {})
    lines = [
        f"# {plan.get('name', '发布核验')}",
        "",
        f"- 发布日：{plan.get('release_date', '')}",
        f"- 负责人：{plan.get('owner', '')}",
        f"- 计划版本：r{plan.get('revision', '')}",
        f"- 核验编号：{snapshot.get('check_id', '')}",
        f"- 核验时间：{snapshot.get('checked_at', '')}",
        "",
        f"**{snapshot.get('summary', '')}**",
        "",
        f"符合 {counts.get('ok', 0)} / 超出 {counts.get('exceeded', 0)} / 待核实 {counts.get('review', 0)} / 未排 {counts.get('unplanned', 0)}。",
        "",
        "## 计划内逐项",
        "",
        "| 素材 | 渠道 | 用途 | 结论 | 依据 | 证据 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for cell in snapshot.get("cells", []):
        if not cell.get("planned"):
            continue
        evidence = cell.get("evidence_id") or "缺证据"
        lines.append(
            "| "
            + " | ".join(
                [
                    _md_cell(cell.get("asset_name")),
                    _md_cell(cell.get("channel_label")),
                    _md_cell(cell.get("placement")),
                    _md_cell(cell.get("status_label")),
                    _md_cell(cell.get("reason")),
                    _md_cell(evidence),
                ]
            )
            + " |"
        )
    lines += ["", "## 未排格", ""]
    unplanned = [cell for cell in snapshot.get("cells", []) if not cell.get("planned")]
    lines.append(f"共 {len(unplanned)} 格未排，不纳入本次发布核验。")
    lines += [
        "",
        "## 复核说明",
        "",
        "本单只按已确认的权利条件和授权证据判断；带「待核实」的条款不能当作可用。",
        "原始证据、授权范围和人工确认记录见同目录的证据索引与证据包。",
        "",
    ]
    return "\n".join(lines)


def asset_register_csv(snapshot: dict[str, Any]) -> str:
    rows = []
    for asset in snapshot.get("assets", []):
        term = asset.get("term") or {}
        rows.append(
            {
                "asset_id": asset.get("id", ""),
                "asset_name": asset.get("name", ""),
                "kind": asset.get("kind", ""),
                "source": asset.get("source_note", ""),
                "term_status": "已确认" if term.get("status") == "confirmed" else "待核实",
                "license_start": term.get("license_start", ""),
                "expiry": term.get("expiry", ""),
                "allowed_channels": "、".join(term.get("allowed_channels") or []),
                "credit": term.get("credit", ""),
                "territory": term.get("territory", ""),
                "restrictions": term.get("restrictions", ""),
                "ambiguity_note": term.get("ambiguity_note", ""),
                "evidence_count": len(asset.get("evidence") or []),
                "revision": term.get("revision", ""),
            }
        )
    return _csv(rows, ASSET_HEADERS)


def evidence_index_csv(snapshot: dict[str, Any]) -> str:
    rows = []
    for asset in snapshot.get("assets", []):
        evidence_rows = asset.get("evidence") or []
        if not evidence_rows:
            rows.append(
                {
                    "asset_id": asset.get("id", ""),
                    "asset_name": asset.get("name", ""),
                    "evidence_id": "",
                    "status": "缺证据",
                }
            )
            continue
        for evidence in evidence_rows:
            rows.append(
                {
                    "asset_id": asset.get("id", ""),
                    "asset_name": asset.get("name", ""),
                    "evidence_id": evidence.get("id", ""),
                    "evidence_title": evidence.get("title", ""),
                    "document_version": evidence.get("document_version", ""),
                    "page": evidence.get("page", ""),
                    "quote": evidence.get("quote", ""),
                    "sha256": evidence.get("sha256", ""),
                    "status": "已确认" if evidence.get("status") == "confirmed" else "待核实",
                    "original_filename": evidence.get("original_filename", ""),
                }
            )
    return _csv(rows, EVIDENCE_HEADERS)


def zip_pack(snapshot: dict[str, Any]) -> bytes:
    files: dict[str, bytes] = {
        "release-check.csv": check_csv(snapshot).encode("utf-8"),
        "release-check.md": check_markdown(snapshot).encode("utf-8"),
        "asset-register.csv": asset_register_csv(snapshot).encode("utf-8"),
        "evidence-index.csv": evidence_index_csv(snapshot).encode("utf-8"),
    }
    for asset in snapshot.get("assets", []):
        for evidence in asset.get("evidence") or []:
            name = str(evidence.get("original_filename") or f"{evidence.get('id', 'evidence')}.txt")
            safe = name.replace("\\", "_").replace("/", "_")
            files[f"evidence/{safe}"] = str(evidence.get("full_text") or evidence.get("quote") or "").encode("utf-8")
    manifest = {
        "product": "Rights Ledger",
        "check_id": snapshot.get("check_id", ""),
        "plan_id": (snapshot.get("plan") or {}).get("id", ""),
        "plan_revision": (snapshot.get("plan") or {}).get("revision", ""),
        "counts": snapshot.get("counts", {}),
        "files": [
            {"path": path, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
            for path, data in sorted(files.items())
        ],
    }
    files["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    out = io.BytesIO()
    fixed = (2026, 11, 30, 0, 0, 0)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(files):
            info = zipfile.ZipInfo(path, date_time=fixed)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            archive.writestr(info, files[path])
    return out.getvalue()


def deterministic_manifest(snapshot: dict[str, Any], files: dict[str, bytes]) -> str:
    payload = {
        "check_id": snapshot.get("check_id", ""),
        "files": [
            {"name": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
            for name, data in sorted(files.items())
        ],
        "generated_from": "release-check snapshot; no wall-clock timestamp",
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def export_bundle(snapshot: dict[str, Any]) -> dict[str, bytes]:
    """The same four text exports plus the zip, used by CLI and tests."""
    files = {
        "release-check.csv": check_csv(snapshot).encode("utf-8"),
        "release-check.md": check_markdown(snapshot).encode("utf-8"),
        "asset-register.csv": asset_register_csv(snapshot).encode("utf-8"),
        "evidence-index.csv": evidence_index_csv(snapshot).encode("utf-8"),
        "evidence-pack.zip": zip_pack(snapshot),
    }
    return files


def now_iso() -> str:
    """A single explicit clock helper for callers that need wall-clock time."""
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


__all__ = [
    "ASSET_HEADERS",
    "CHECK_HEADERS",
    "EVIDENCE_HEADERS",
    "asset_register_csv",
    "check_csv",
    "check_markdown",
    "deterministic_manifest",
    "evidence_index_csv",
    "export_bundle",
    "now_iso",
    "zip_pack",
]
