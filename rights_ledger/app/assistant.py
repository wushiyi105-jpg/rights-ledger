"""AI draft extraction: the model proposes fields; a human still saves the asset."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from rights_ledger.ports.model_client import ModelClient, ModelError


class SourceRef(BaseModel):
    field: str = ""
    page: str = ""
    quote: str = ""


class Extraction(BaseModel):
    fields: dict[str, Any] = Field(default_factory=dict)
    sources: list[SourceRef] = Field(default_factory=list)
    missing: list[Any] = Field(default_factory=list)
    notes: list[Any] = Field(default_factory=list)


def _text(value: Any) -> str:
    if isinstance(value, list):
        return "，".join(str(item).strip() for item in value if str(item).strip())
    return str(value).strip()


def _missing_text(item: Any) -> str:
    if isinstance(item, dict):
        field = str(item.get("field") or "").strip()
        reason = str(item.get("reason") or "模型未提供").strip()
        return f"{field}：{reason}" if field else reason
    return str(item).strip()


def generate_draft(
    text: str,
    client: ModelClient,
    ai_fields: list[dict[str, Any]],
    model_label: str = "",
) -> dict[str, Any]:
    if not text.strip():
        raise ModelError("empty_input", "请先粘贴或输入授权文件里的原文")
    payload = client.propose_fields(text.strip())
    extraction = Extraction.model_validate(payload)
    allowed = {str(field["name"]): field for field in ai_fields}
    fields: dict[str, str] = {}
    proposals: list[dict[str, str]] = []
    source_by_field = {source.field: source for source in extraction.sources if source.field}
    missing: list[str] = []
    for name, spec in allowed.items():
        raw = extraction.fields.get(name)
        value = _text(raw) if raw is not None else ""
        if not value:
            missing.append(f"{spec.get('label', name)}：模型未提供，待人工补")
            continue
        value = value[:2000]
        fields[name] = value
        source = source_by_field.get(name)
        source_text = model_label or "模型输出"
        if source and (source.page or source.quote):
            source_text = f"{source_text} · 第 {source.page or '—'} 页 · {source.quote[:80]}"
        proposals.append(
            {
                "field": name,
                "label": str(spec.get("label", name)),
                "value": value,
                "status": "待确认",
                "source": source_text,
            }
        )
    for item in extraction.missing:
        text_item = _missing_text(item)
        if text_item and text_item not in missing:
            missing.append(text_item)
    for note in extraction.notes:
        text_note = str(note).strip()
        if text_note and text_note not in missing:
            missing.append(f"说明：{text_note}")
    summary = f"识别 {len(fields)} 个字段；{len(proposals)} 个候选待核对，{len(missing)} 项缺失。"
    return {
        "fields": fields,
        "field_proposals": proposals,
        "missing": missing,
        "notes": [str(note) for note in extraction.notes],
        "summary": summary,
        "ready": bool(fields),
        "needs_review": True,
        "model_label": model_label,
    }


__all__ = ["Extraction", "SourceRef", "generate_draft"]
