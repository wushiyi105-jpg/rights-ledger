from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from rights_ledger.adapters import db
from rights_ledger.app import service
from rights_ledger.app.ai_review import build_context, run_review
from rights_ledger.iface import web
from rights_ledger.iface.settings_store import SettingsStore


def _fp() -> str:
    from rights_ledger.iface import web

    return web.review_task.config_fingerprint(web.settings_store.ai_config() or {})


ROOT = Path(__file__).resolve().parents[1]


def _clean_check() -> dict:
    return {
        "id": "chk-clean",
        "snapshot": {
            "plan": {
                "id": "P",
                "name": "干净计划",
                "release_date": "2026-12-20",
                "owner": "林岚",
                "revision": 1,
                "status": "on",
            },
            "summary": "计划内逐格均符合已录条件。",
            "counts": {"planned": 2, "ok": 2, "exceeded": 0, "review": 0, "unplanned": 0},
            "cells": [
                {
                    "asset_id": "AST-1",
                    "asset_name": "素材 A",
                    "asset_kind": "图片",
                    "channel": "web",
                    "channel_label": "官网",
                    "placement": "头图",
                    "planned": True,
                    "status": "ok",
                    "status_label": "符合",
                    "reason": "期限内已录授权",
                    "evidence_id": "EV-1",
                    "evidence_title": "授权函",
                    "document_version": "v1",
                    "page": "1",
                    "expiry": "2027-12-31",
                    "allowed_channels": ["web"],
                    "credit": "作者",
                },
                {
                    "asset_id": "AST-2",
                    "asset_name": "素材 B",
                    "asset_kind": "图片",
                    "channel": "social",
                    "channel_label": "社交",
                    "placement": "配图",
                    "planned": True,
                    "status": "ok",
                    "status_label": "符合",
                    "reason": "期限内已录授权",
                    "evidence_id": "EV-2",
                    "evidence_title": "授权函",
                    "document_version": "v1",
                    "page": "1",
                    "expiry": "2027-12-31",
                    "allowed_channels": ["social"],
                    "credit": "作者",
                },
            ],
            "assets": [],
        },
    }


class FakeReviewModel:
    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "plan_context":
            if context["counts"]["problems"]:
                return {"action": "exceptions", "args": {}, "reason": "有超出或待核实格"}
            return {"action": "finish", "args": {}, "reason": "资料足够"}
        if last["tool"] == "exceptions":
            first = context["exceptions"][0]
            return {
                "action": "cell_context",
                "args": {"cell_key": f"{first['asset_id']}|{first['channel']}"},
                "reason": "读取第一条异常格",
            }
        if last["tool"] == "cell_context":
            return {"action": "review_basis", "args": {}, "reason": "读取发布依据"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}

    def judge_trace(self, context, history):
        first = context["exceptions"][0] if context["exceptions"] else None
        severity = "high" if context["counts"]["problems"] else "none"
        citations = [{"source": "metric:超出", "label": "超出", "value": str(context["counts"]["exceeded"])}]
        if first:
            citations.append(
                {
                    "source": f"cell:{first['asset_id']}.{first['channel']}.reason",
                    "label": "异常格原因",
                    "value": first["reason"],
                }
            )
        citations.append({"source": "tool:2", "label": "异常清单工具", "value": "待处理格"})
        return {
            "severity": severity,
            "categories": ["超出授权渠道"] if severity == "high" else [],
            "rationale": "本次存在超出或待核实格，不能直接按计划对外发布。",
            "citations": citations,
            "uncertainties": ["授权期限与渠道需人工复核原件"],
        }

    def explain_trace(self, context, history, judgment):
        first = context["exceptions"][0] if context["exceptions"] else None
        citations = []
        if first:
            citations.append(
                {
                    "source": f"cell:{first['asset_id']}.{first['channel']}.asset_name",
                    "label": "异常素材",
                    "value": first["asset_name"],
                }
            )
        return {
            "summary": "有异常格先补授权或改渠道，再进入发布复核。",
            "points": ["超出项必须换素材、改渠道或补授权。", "待核实项先补证据或澄清条款。"],
            "citations": citations,
            "uncertainty": "",
        }

    def generate_memo(self, context, history, judgment, explanation):
        body = (
            "一、当前权利状态：计划内有超出与待核实格。\n"
            "二、提交前必须先处理：超出项换素材、改渠道或补授权；待核实项补证据。\n"
            "三、交接给复核人：核对证据原件、期限、渠道与署名后再发布。\n"
            "四、边界：不核验证据真伪与合同法律效力。"
        )
        return {"title": "权利处置备忘录（草稿）", "body": body, "citations": []}

    def propose_fields(self, text):
        return {"fields": {}}

    def test_connection(self):
        return None


def test_build_context_counts_and_excludes_paths():
    check = service.check_detail("chk-mist-v4")
    context = build_context(check)
    assert context["counts"]["planned"] == 15
    assert context["counts"]["problems"] >= 1
    dumped = json.dumps(context, ensure_ascii=False)
    assert "uploads" not in dumped
    assert "full_text" not in dumped
    assert "evidence_title" in dumped


def test_run_review_uses_tool_results_and_injects_pending_notice():
    check = service.check_detail("chk-mist-v4")
    review = run_review(check, FakeReviewModel(), model_label="fake")
    assert review["counts"]["problems"] >= 1
    assert [step["tool"] for step in review["tool_trace"]] == [
        "plan_context",
        "exceptions",
        "cell_context",
        "review_basis",
        "finish",
    ]
    assert review["judgment"]["severity"] == "high"
    assert any(item["source"].startswith("cell:") for item in review["judgment"]["citations"])
    assert "待核实：" in review["memo"]["body"]
    assert any("证据" in item or "合同" in item or "成品" in item for item in review["judgment"]["uncertainties"])
    assert "核验边界" in review["memo"]["body"]


def test_clean_check_finishes_after_context_without_pending_notice():
    review = run_review(_clean_check(), FakeReviewModel(), model_label="fake")
    assert [step["tool"] for step in review["tool_trace"]] == ["plan_context", "finish"]
    assert review["counts"]["problems"] == 0
    assert review["judgment"]["severity"] == "none"
    assert "待核实：" not in review["memo"]["body"]
    assert "核验边界" in review["memo"]["body"]


def test_review_page_save_conflict_and_markdown(clean_db, tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "settings.json")
    store.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "settings_store", store)
    monkeypatch.setattr(web, "build_model_client", lambda config: FakeReviewModel())
    client = TestClient(web.app)

    consent = client.get("/app/checks/chk-mist-v4/review")
    assert consent.status_code == 200
    assert "复核前确认" in consent.text

    response = client.post(
        "/app/checks/chk-mist-v4/review",
        data={"confirm_send": "1", "config_fingerprint": _fp()},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"].startswith("/app/reviews/")
    review_id = response.headers["location"].rsplit("/", 1)[-1]

    page = client.get(f"/app/reviews/{review_id}")
    assert page.status_code == 200
    assert "高风险" in page.text
    assert "工具轨迹" in page.text
    assert "权利处置备忘录" in page.text

    body = "人工复核：先补超出项授权，再发布。"
    saved = client.post(
        f"/app/reviews/{review_id}/memo",
        data={
            "memo_body": body,
            "expected_revision": "1",
        },
        follow_redirects=False,
    )
    assert saved.status_code == 303
    page = client.get(f"/app/reviews/{review_id}?saved=1")
    assert "权利处置备忘录已保存" in page.text
    assert body in page.text

    stale = client.post(
        f"/app/reviews/{review_id}/memo",
        data={
            "memo_body": "旧页面这次编辑不能丢。",
            "expected_revision": "1",
        },
        follow_redirects=False,
    )
    assert stale.status_code == 409
    assert "旧页面这次编辑不能丢" in stale.text
    assert "可直接再次保存" in stale.text
    assert 'name="expected_revision" value="2"' in stale.text

    recovered = client.post(
        f"/app/reviews/{review_id}/memo",
        data={
            "memo_body": "旧页面这次编辑不能丢。",
            "expected_revision": "2",
        },
        follow_redirects=False,
    )
    assert recovered.status_code == 303

    exported = client.get(f"/app/reviews/{review_id}.md")
    assert exported.status_code == 200
    assert "旧页面这次编辑不能丢" in exported.text
    assert "cell:" in exported.text

    # 复核草稿落在 legacy records 表，不影响业务核验单。
    assert db.get_review(review_id)["kind"] == "rights-review"


class FeedbackModel(FakeReviewModel):
    """同一份发布计划里按上一步工具的真实返回值改选动作。"""

    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "plan_context":
            return {"action": "exceptions", "args": {}, "reason": "先读异常格清单"}
        if last["tool"] == "exceptions":
            if last.get("error"):
                return {"action": "finish", "args": {}, "reason": "异常格清单读取失败，停止并请人工确认"}
            exceptions = last.get("result", {}).get("exceptions") or []
            if exceptions:
                first = exceptions[0]
                return {
                    "action": "cell_context",
                    "args": {"cell_key": f"{first['asset_id']}|{first['channel']}"},
                    "reason": "读到异常格，核对第一格",
                }
            return {"action": "review_basis", "args": {}, "reason": "工具返回无异常，改看发布依据"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}


def test_same_planner_branches_on_controlled_tool_result(monkeypatch):
    import rights_ledger.app.ai_review as review_mod

    check = _clean_check()
    check["snapshot"]["cells"][0]["status"] = "review"
    check["snapshot"]["cells"][0]["status_label"] = "待复核"
    check["snapshot"]["counts"] = {"planned": 2, "ok": 1, "exceeded": 0, "review": 1, "unplanned": 0}
    real = review_mod.execute_tool
    mode = {"value": "dirty"}

    def controlled(name, args, context):
        if name == "exceptions":
            if mode["value"] == "error":
                raise review_mod.ReviewError("异常格清单暂时不可读")
            if mode["value"] == "clean":
                return {
                    "exceptions": [],
                    "exceeded": [],
                    "review": [],
                    "count": 0,
                    "summary": "计划内没有超出或待核实项。",
                }
        return real(name, args, context)

    monkeypatch.setattr(review_mod, "execute_tool", controlled)
    model = FeedbackModel()

    dirty = run_review(check, model, model_label="fake-model")
    assert dirty["tool_trace"][1]["tool"] == "exceptions"
    assert dirty["tool_trace"][2]["tool"] == "cell_context"
    first = dirty["tool_trace"][1]["result"]["exceptions"][0]
    assert dirty["tool_trace"][2]["args"]["cell_key"] == f"{first['asset_id']}|{first['channel']}"

    mode["value"] = "clean"
    clean = run_review(check, model, model_label="fake-model")
    assert clean["tool_trace"][1]["result"]["count"] == 0
    assert clean["tool_trace"][2]["tool"] == "review_basis"

    mode["value"] = "error"
    failed = run_review(check, model, model_label="fake-model")
    assert "不可读" in failed["tool_trace"][1]["error"]
    assert failed["tool_trace"][2]["tool"] == "finish"
    assert "读取失败" in failed["tool_trace"][2]["summary"]
