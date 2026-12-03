"""AI 权利复核：判断、解释、处置备忘录，以及读取工具结果的有限规划。

模型只读应用层整理过的发布计划、逐格结论、期限/渠道/署名条件和工具返回。
是否超出授权、是否待核实由领域层矩阵计算；工具不接受任意素材编号、文件路径、
SQL 或网络地址。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, ValidationError

from rights_ledger.ports.model_client import ModelClient, ModelError

MAX_STEPS = 5
MAX_TEXT = 6000
LIMITS = "只核对本次核验快照内已登记的素材、授权证据、期限、渠道与署名条件；不核验证据真伪、合同法律效力、成品署名是否落地，也不补登未录入的口头授权。"
ALLOWED_TOOLS = {
    "plan_context": "读取本次发布计划的名称、发布日、负责人、摘要和逐格统计；无参数。",
    "exceptions": "读取本次计划内超出或待核实的格子；无参数。",
    "cell_context": "读取一个计划内格子的素材、渠道、用途、期限、已录渠道、署名、证据与原因；参数只能是本次清单内的 cell_key。",
    "review_basis": "按领域层结果汇总超出项、待核实项和可发布前置条件；无参数。",
}


class ReviewError(ValueError):
    """用户可读的复核失败；页面保留原核验单并给重试/手工处理入口。"""


class Citation(BaseModel):
    source: str = Field(default="", max_length=120)
    label: str = Field(default="", max_length=160)
    value: str = Field(default="", max_length=240)


class Judgment(BaseModel):
    severity: Literal["none", "low", "medium", "high"]
    categories: list[str] = Field(default_factory=list, max_length=8)
    rationale: str = Field(min_length=1, max_length=2000)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainties: list[str] = Field(default_factory=list, max_length=8)


class Explanation(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    points: list[str] = Field(default_factory=list, max_length=8)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainty: str = Field(default="", max_length=600)


class Memo(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=MAX_TEXT)
    citations: list[Citation] = Field(default_factory=list, max_length=12)


class PlanDecision(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    args: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(default="", max_length=600)


def _text(value: Any, limit: int = 240) -> str:
    return str(value if value is not None else "")[:limit]


def _planned_cells(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    cells: list[dict[str, Any]] = []
    for cell in snapshot.get("cells", []):
        if not cell.get("planned"):
            continue
        cells.append(
            {
                "asset_id": _text(cell.get("asset_id"), 24),
                "asset_name": _text(cell.get("asset_name"), 120),
                "asset_kind": _text(cell.get("asset_kind"), 24),
                "channel": _text(cell.get("channel"), 24),
                "channel_label": _text(cell.get("channel_label"), 24),
                "placement": _text(cell.get("placement"), 160),
                "status": _text(cell.get("status"), 20),
                "status_label": _text(cell.get("status_label"), 40),
                "reason": _text(cell.get("reason"), 400),
                "evidence_id": _text(cell.get("evidence_id"), 24),
                "evidence_title": _text(cell.get("evidence_title"), 120),
                "document_version": _text(cell.get("document_version"), 80),
                "page": _text(cell.get("page"), 24),
                "expiry": _text(cell.get("expiry"), 20),
                "allowed_channels": [str(item) for item in (cell.get("allowed_channels") or [])],
                "credit": _text(cell.get("credit"), 120),
            }
        )
    return cells


def _cell_key(cell: dict[str, Any]) -> str:
    return f"{cell['asset_id']}|{cell['channel']}"


def build_context(check: dict[str, Any]) -> dict[str, Any]:
    """只发送复核所需的业务字段；证据原文、Key、设置和原始表单不进模型。"""
    snapshot = check.get("snapshot") or {}
    plan = snapshot.get("plan") or {}
    raw_counts = snapshot.get("counts") or {}
    cells = _planned_cells(snapshot)
    counts = {
        "planned": int(raw_counts.get("planned", 0)),
        "ok": int(raw_counts.get("ok", 0)),
        "exceeded": int(raw_counts.get("exceeded", 0)),
        "review": int(raw_counts.get("review", 0)),
        "unplanned": int(raw_counts.get("unplanned", 0)),
    }
    counts["problems"] = counts["exceeded"] + counts["review"]
    metrics = [
        {"label": "计划内用项", "value": str(counts["planned"])},
        {"label": "符合", "value": str(counts["ok"])},
        {"label": "超出", "value": str(counts["exceeded"])},
        {"label": "待核实", "value": str(counts["review"])},
        {"label": "未排", "value": str(counts["unplanned"])},
    ]
    exceptions = [cell for cell in cells if cell["status"] in ("exceeded", "review")]
    return {
        "check_id": _text(check.get("id"), 40),
        "plan": {
            "id": _text(plan.get("id"), 24),
            "name": _text(plan.get("name"), 160),
            "release_date": _text(plan.get("release_date"), 20),
            "owner": _text(plan.get("owner"), 80),
            "revision": int(plan.get("revision", 1) or 1),
            "status": _text(plan.get("status"), 20),
        },
        "summary": _text(snapshot.get("summary"), 2000),
        "cells": cells,
        "exceptions": exceptions,
        "metrics": metrics,
        "counts": counts,
        "allowed_tools": ALLOWED_TOOLS,
        "limits": LIMITS,
    }


def _tool_plan_context(context: dict[str, Any]) -> dict[str, Any]:
    plan = context["plan"]
    counts = context["counts"]
    return {
        "plan": plan,
        "summary": context["summary"],
        "counts": counts,
        "metrics": context["metrics"],
        "quick_summary": (
            f"计划「{plan['name']}」发布日 {plan['release_date']}；{counts['planned']} 项计划内用项，"
            f"{counts['ok']} 项符合，{counts['exceeded']} 项超出，{counts['review']} 项待核实，"
            f"{counts['unplanned']} 格未排。"
        ),
    }


def _tool_exceptions(context: dict[str, Any]) -> dict[str, Any]:
    exceptions = context["exceptions"]
    return {
        "exceptions": exceptions,
        "exceeded": [item for item in exceptions if item["status"] == "exceeded"],
        "review": [item for item in exceptions if item["status"] == "review"],
        "count": len(exceptions),
        "summary": (
            f"{len([item for item in exceptions if item['status'] == 'exceeded'])} 项超出、"
            f"{len([item for item in exceptions if item['status'] == 'review'])} 项待核实。"
            if exceptions
            else "计划内没有超出或待核实项。"
        ),
    }


def _tool_cell_context(context: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    if set(args) - {"cell_key"}:
        raise ReviewError("cell_context 只接受 cell_key 参数")
    cell_key = _text(args.get("cell_key"), 60).strip()
    if not cell_key:
        raise ReviewError("cell_context 需要本次清单中的 cell_key")
    item = next((row for row in context["cells"] if _cell_key(row) == cell_key), None)
    if item is None:
        raise ReviewError("该格子不在本次发布计划中，不能读取任意素材")
    return {
        "cell_key": cell_key,
        "asset_id": item["asset_id"],
        "asset_name": item["asset_name"],
        "asset_kind": item["asset_kind"],
        "channel": item["channel"],
        "channel_label": item["channel_label"],
        "placement": item["placement"],
        "status": item["status"],
        "status_label": item["status_label"],
        "reason": item["reason"],
        "evidence_id": item["evidence_id"],
        "evidence_title": item["evidence_title"],
        "document_version": item["document_version"],
        "page": item["page"],
        "expiry": item["expiry"],
        "allowed_channels": item["allowed_channels"],
        "credit": item["credit"],
        "summary": f"{item['asset_name']} · {item['channel_label']}（{item['placement'] or '本次计划'}）：{item['status_label']}。",
    }


def _tool_review_basis(context: dict[str, Any]) -> dict[str, Any]:
    counts = context["counts"]
    actions: list[str] = []
    if counts["exceeded"]:
        actions.append("超出项必须换素材、改渠道或补授权；未处理前不要对外发布该格子。")
    if counts["review"]:
        actions.append("待核实项先补授权证据或澄清模糊条款；不能把待核实当作可用授权。")
    if counts["problems"] == 0:
        actions.append("计划内均符合已录条件；仍建议人工复核证据原件与成品署名后再发布。")
    return {
        "safe_to_publish": counts["problems"] == 0,
        "exceeded_count": counts["exceeded"],
        "review_count": counts["review"],
        "actions": actions,
        "limits": LIMITS,
        "summary": (
            f"还有 {counts['exceeded']} 项超出、{counts['review']} 项待核实；不能直接按本次计划发布。"
            if counts["problems"]
            else "计划内逐格均符合已录条件；可进入人工证据与署名复核后再发布。"
        ),
        "note": "是否超出、是否待核实由领域层按本次快照计算；模型只解释和起草建议。",
    }


def execute_tool(name: str, args: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    if name not in ALLOWED_TOOLS:
        raise ReviewError(f"未登记的工具：{name}")
    if not isinstance(args, dict):
        raise ReviewError("工具参数必须是对象")
    if name != "cell_context" and args:
        raise ReviewError(f"{name} 不接受参数")
    if name == "plan_context":
        return _tool_plan_context(context)
    if name == "exceptions":
        return _tool_exceptions(context)
    if name == "cell_context":
        return _tool_cell_context(context, args)
    if name == "review_basis":
        return _tool_review_basis(context)
    raise ReviewError(f"未登记的工具：{name}")


def _resolve_source(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    source: str,
) -> tuple[str, str] | None:
    source = source.strip()
    if source == "summary":
        return "核验摘要", context["summary"]
    if source.startswith("metric:"):
        label = source.split(":", 1)[1]
        metric = next((item for item in context["metrics"] if item["label"] == label), None)
        if metric is None:
            return None
        return f"指标 · {label}", metric["value"]
    if source.startswith("cell:"):
        rest = source.split(":", 1)[1]
        if "." not in rest:
            return None
        asset_id, tail = rest.split(".", 1)
        channel, field = tail.split(".", 1) if "." in tail else (tail, "")
        item = next(
            (row for row in context["cells"] if row["asset_id"] == asset_id and row["channel"] == channel), None
        )
        if item is None or field not in item:
            return None
        return f"格子 {item['asset_name']} · {item['channel_label']} · {field}", str(item[field])
    if source.startswith("tool:"):
        try:
            step_no = int(source.split(":", 1)[1])
        except ValueError:
            return None
        step = next((item for item in history if int(item.get("step", 0)) == step_no), None)
        if step is None or step.get("error"):
            return None
        return f"工具 {step['tool']} 第 {step_no} 步", str(step.get("summary") or "")[:200]
    return None


def _normalize_citations(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    raw: list[Citation],
) -> tuple[list[dict[str, str]], list[str]]:
    citations: list[dict[str, str]] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for citation in raw:
        source = citation.source.strip()
        if not source or source in seen:
            continue
        resolved = _resolve_source(context, history, source)
        if resolved is None:
            dropped.append(source)
            continue
        label, value = resolved
        citations.append({"source": source, "label": label, "value": value})
        seen.add(source)
    return citations, dropped


SEVERITY_RANK = {"none": 0, "low": 1, "medium": 2, "high": 3}


def _floor_severity(counts: dict[str, Any]) -> str:
    if counts["exceeded"]:
        return "high"
    if counts["review"]:
        return "medium"
    return "none"


def _parse_judgment(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        judgment = Judgment.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型判断字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, judgment.citations)
    counts = context["counts"]
    floor = _floor_severity(counts)
    severity: str = judgment.severity
    if counts["problems"] and SEVERITY_RANK[severity] < SEVERITY_RANK[floor]:
        severity = floor
    uncertainties = [str(item)[:400] for item in judgment.uncertainties] + [f"来源未定位：{item}" for item in dropped]
    if counts["problems"]:
        note = f"本次有 {counts['exceeded']} 项超出、{counts['review']} 项待核实，未通过发布前权利检查"
        if not any("超出" in item or "待核实" in item for item in uncertainties):
            uncertainties.append(note)
    if not any("证据" in item or "合同" in item or "成品" in item for item in uncertainties):
        uncertainties.append(LIMITS)
    return {
        "severity": severity,
        "categories": [str(item)[:60] for item in judgment.categories],
        "rationale": judgment.rationale,
        "citations": citations,
        "uncertainties": uncertainties,
    }


def _parse_explanation(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        explanation = Explanation.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型解释字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, explanation.citations)
    counts = context["counts"]
    fact = (
        f"领域层结果：{counts['planned']} 项计划内用项，{counts['ok']} 项符合，"
        f"{counts['exceeded']} 项超出，{counts['review']} 项待核实，{counts['unplanned']} 格未排。"
    )
    points = [fact] + [str(item)[:500] for item in explanation.points]
    uncertainty = explanation.uncertainty
    if dropped:
        uncertainty = (uncertainty + "；" if uncertainty else "") + f"来源未定位：{', '.join(dropped)}"
    if not uncertainty:
        uncertainty = LIMITS
    return {
        "summary": explanation.summary,
        "points": points,
        "citations": citations,
        "uncertainty": uncertainty,
    }


def _parse_memo(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        memo = Memo.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型生成字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, memo.citations)
    body = memo.body.strip()
    if not body:
        raise ReviewError("模型没有生成可保存的权利处置备忘录")
    counts = context["counts"]
    pending_notice = ""
    if counts["problems"]:
        pending_notice = (
            f"待核实：{counts['exceeded']} 项超出、{counts['review']} 项待核实；未处理前不要按本次计划对外发布。"
        )
        if pending_notice not in body:
            body = (body[: MAX_TEXT - len(pending_notice) - 2].rstrip() + "\n\n" + pending_notice).strip()
    boundary = f"核验边界：{LIMITS}"
    if boundary not in body:
        body = (body[: MAX_TEXT - len(boundary) - 2].rstrip() + "\n\n" + boundary).strip()
    return {
        "title": memo.title,
        "body": body,
        "citations": citations,
        "dropped_sources": dropped,
        "pending_notice": pending_notice,
        "saved_at": "",
        "edited_at": "",
    }


def run_review(
    check: dict[str, Any], client: ModelClient, model_label: str = "", tool_executor: Callable[..., Any] | None = None
) -> dict[str, Any]:
    tool_call = tool_executor or execute_tool

    context = build_context(check)
    first = tool_call("plan_context", {}, context)
    history: list[dict[str, Any]] = [
        {
            "step": 1,
            "tool": "plan_context",
            "args": {},
            "summary": first["quick_summary"],
            "result": first,
        }
    ]
    stop_reason = "step_limit"
    for step_no in range(2, MAX_STEPS + 1):
        try:
            raw = client.plan_trace(context, history)
            decision = PlanDecision.model_validate(raw)
        except ModelError:
            raise
        except ValidationError:
            stop_reason = "invalid_action"
            break
        if decision.action == "finish":
            stop_reason = "finished"
            history.append(
                {
                    "step": step_no,
                    "tool": "finish",
                    "args": {},
                    "summary": decision.reason or "模型判断资料已足够，结束规划",
                    "result": {},
                }
            )
            break
        key = (decision.action, json.dumps(decision.args, ensure_ascii=False, sort_keys=True))
        if any(
            item["tool"] == decision.action
            and json.dumps(item.get("args", {}), ensure_ascii=False, sort_keys=True) == key[1]
            for item in history
        ):
            stop_reason = "duplicate_action"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": "重复调用同一工具和参数，已停止",
                    "summary": "重复动作，已停止",
                }
            )
            break
        try:
            tool_result = tool_call(decision.action, decision.args, context)
        except ReviewError as exc:
            stop_reason = "tool_error"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": str(exc),
                    "summary": f"工具失败：{exc}",
                }
            )
            continue
        history.append(
            {
                "step": step_no,
                "tool": decision.action,
                "args": decision.args,
                "summary": str(tool_result.get("summary") or "工具返回结果"),
                "result": tool_result,
            }
        )
        stop_reason = "max_steps"
    if stop_reason == "step_limit":
        stop_reason = "max_steps"

    judgment = _parse_judgment(client.judge_trace(context, history), context, history)
    explanation = _parse_explanation(client.explain_trace(context, history, judgment), context, history)
    memo = _parse_memo(client.generate_memo(context, history, judgment, explanation), context, history)
    severity_label = {
        "none": "无风险",
        "low": "低风险",
        "medium": "中风险",
        "high": "高风险",
    }.get(judgment["severity"], judgment["severity"])
    counts = context["counts"]
    return {
        "mode": "rights-review",
        "source_check_id": context["check_id"],
        "plan": context["plan"],
        "title": f"权利复核 · {context['plan']['name']}",
        "status": context["plan"]["status"],
        "revision": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model_label": model_label,
        "sent_scope": {
            "fields": "核验单 ID、计划名、发布日、负责人、摘要、逐格统计、素材/渠道/用途/期限/已录渠道/署名/证据与工具返回",
            "excluded": "证据原文、上传文件、本地路径、模型 Key、设置和原始表单",
        },
        "judgment": judgment,
        "explanation": explanation,
        "memo": memo,
        "tool_trace": history,
        "stop_reason": stop_reason,
        "severity_label": severity_label,
        "counts": counts,
        "summary": f"{severity_label} · {judgment['rationale'][:80]}",
    }


def review_markdown(review: dict[str, Any]) -> str:
    result = review.get("result") or {}
    memo = result.get("memo") or {}
    judgment = result.get("judgment") or {}
    explanation = result.get("explanation") or {}
    lines = [
        f"# {memo.get('title', '权利处置备忘录')}",
        "",
        f"- 核验单：{result.get('source_check_id', '')}",
        f"- 发布计划：{(result.get('plan') or {}).get('name', '')}",
        f"- 判断：{result.get('severity_label', '')}",
        f"- 计划状态：{result.get('status', '')}",
        "",
        "## 判断",
        "",
        str(judgment.get("rationale", "")),
        "",
    ]
    for item in judgment.get("uncertainties", []):
        lines.append(f"- 待核实：{item}")
    lines += ["", "### 判断引用", ""]
    for item in judgment.get("citations", []):
        lines.append(f"- `{item['source']}` · {item['label']}：{item['value']}")
    lines += ["", "## 解释", "", str(explanation.get("summary", "")), ""]
    for item in explanation.get("points", []):
        lines.append(f"- {item}")
    if explanation.get("uncertainty"):
        lines += ["", f"待核实：{explanation['uncertainty']}"]
    lines += ["", "## 工具轨迹", "", "| 步 | 工具 | 返回摘要 | 错误 |", "| --- | --- | --- | --- |"]
    for step in result.get("tool_trace", []):
        lines.append(
            f"| {step.get('step', '')} | `{step.get('tool', '')}` | "
            f"{str(step.get('summary', '')).replace('|', '/')} | {str(step.get('error', '') or '').replace('|', '/')} |"
        )
    lines += ["", "## 权利处置备忘录", "", str(memo.get("body", "")), ""]
    if memo.get("edited_at"):
        lines.append(f"最后编辑：{memo['edited_at']}")
    return "\n".join(lines).rstrip() + "\n"


__all__ = [
    "ALLOWED_TOOLS",
    "Citation",
    "Explanation",
    "Judgment",
    "Memo",
    "PlanDecision",
    "ReviewError",
    "build_context",
    "execute_tool",
    "review_markdown",
    "run_review",
]
