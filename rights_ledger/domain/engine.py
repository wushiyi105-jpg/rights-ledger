"""素材权利：期限、渠道、署名与证据。"""
from __future__ import annotations

from datetime import date
from typing import Any

from ._base import DomainError, finish, list_section, rows, table_section


def run(fields: dict[str, Any]) -> dict[str, Any]:
    assets = rows(str(fields.get("assets", "")), ("asset", "kind", "expiry", "channels", "credit", "evidence"), "素材")
    plan = rows(str(fields.get("plan", "")), ("asset", "channel"), "发布计划")
    by_asset = {a["asset"]: a for a in assets}
    out, issues, pending = [], [], []
    for p in plan:
        a = by_asset.get(p["asset"])
        if a is None:
            raise DomainError(f"发布计划引用未知素材：{p['asset']}")
        channel = p["channel"].strip()
        allowed = [x.strip() for x in a["channels"].split(";")]
        try:
            expiry = date.fromisoformat(a["expiry"])
        except ValueError:
            raise DomainError(f"期限格式错误：{a['asset']}")
        state = "符合"
        if not a["evidence"].strip():
            state = "待核实"
            pending.append(f"{a['asset']}：缺少授权证据")
        elif expiry < date(2026, 11, 28):
            state = "超出"
            issues.append(f"{a['asset']}：{expiry} 已过期限")
        elif channel not in allowed:
            state = "超出"
            issues.append(f"{a['asset']}：未授权 {channel} 渠道")
        out.append([a["asset"], a["kind"], p["channel"], a["credit"], a["evidence"] or "缺", state])
    status = "partial" if issues else "ok"
    summary = f"{len(plan)} 项发布检查，{len(issues)} 项超出，{len(pending)} 项待核实。"
    sections = [table_section("发布核验", ["素材", "类型", "渠道", "署名", "证据", "结论"], out),
                list_section("超出与待核实", issues + pending or ["全部符合已录条件。"])]
    return finish(status, "发布权利核验", summary,
                  [{"label": "检查项", "value": str(len(plan))}, {"label": "超出", "value": str(len(issues)), "tone": "bad" if issues else "good"},
                   {"label": "待核实", "value": str(len(pending)), "tone": "warn" if pending else "good"}],
                  sections, "发布核验.csv", ["asset", "kind", "channel", "credit", "evidence", "status"], out)
