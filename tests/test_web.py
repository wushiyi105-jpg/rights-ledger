import re

from fastapi.testclient import TestClient

from rights_ledger.adapters import db
from rights_ledger.iface import web
from rights_ledger.iface.config import PRODUCT
from rights_ledger.iface.settings_store import SettingsStore
from rights_ledger.ports.model_client import ModelError


class FakeModel:
    def __init__(self, fields=None):
        self.fields = fields or {
            "name": "雾港主视觉（草稿）",
            "kind": "图片",
            "source_note": "摄影：阿岚",
            "evidence_title": "授权确认函",
            "document_version": "2026-03-12 / v1",
            "page": "2",
            "quote": "授权渠道：官网、社交媒体、印刷物料。",
            "expiry": "2027-12-31",
            "channels": "web,social,print",
            "credit": "摄影 阿岚",
            "territory": "中国大陆",
        }

    def propose_fields(self, text: str):
        assert text.strip()
        return {
            "fields": self.fields,
            "sources": [{"field": "expiry", "page": "2", "quote": "自 2026-03-12 起至 2027-12-31 止"}],
            "missing": [{"field": "restrictions", "reason": "原文没有写限制"}],
        }

    def test_connection(self):
        return None


class FailingModel:
    def propose_fields(self, text: str):
        raise ModelError("timeout", "模型请求超过 20 秒")

    def test_connection(self):
        raise ModelError("http", "Key 无效或没有权限")


def client():
    return TestClient(web.app)


def test_landing_workbench_and_status_evidence(clean_db):
    c = client()
    home = c.get("/")
    assert home.status_code == 200
    assert "这张图能不能投这个渠道" in home.text
    assert "10" in home.text and "2" in home.text and "3" in home.text
    workbench = c.get("/app")
    assert workbench.status_code == 200
    assert "素材 × 渠道" in workbench.text
    assert "15 项计划" in workbench.text
    assert "旧版票根插画" in workbench.text
    assert "待核实" in workbench.text


def test_asset_evidence_and_plan_pages(clean_db):
    c = client()
    assert c.get("/app/assets").status_code == 200
    asset = c.get("/app/assets/AST-004")
    assert asset.status_code == 200
    assert "缺授权证据" in asset.text
    assert "品牌相关传播是否包含邮件 EDM" in asset.text
    evidence = c.get("/app/evidence/EV-005")
    assert evidence.status_code == 200
    assert "仅限印刷品随附使用" in evidence.text
    download = c.get("/app/evidence/EV-001/download")
    assert download.status_code == 200
    assert "授权确认函" in download.text
    assert "filename*=UTF-8''" in download.headers["content-disposition"]
    plan = c.get("/app/plans/plan-mist-2026")
    assert plan.status_code == 200
    assert "保存并重新核验" in plan.text
    assert plan.text.count('type="checkbox" name="cell"') == 24


def test_check_downloads_have_real_content(clean_db):
    c = client()
    page = c.get("/app/checks/chk-mist-v4")
    assert page.status_code == 200
    assert "证据包" in page.text
    csv_response = c.get("/app/checks/chk-mist-v4.csv")
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"].startswith("text/csv")
    assert csv_response.content.startswith(b"\xef\xbb\xbf")
    md = c.get("/app/checks/chk-mist-v4.md")
    assert md.status_code == 200
    assert "发布核验" in md.text
    zip_response = c.get("/app/checks/chk-mist-v4.zip")
    assert zip_response.status_code == 200
    assert zip_response.content.startswith(b"PK")
    assert len(zip_response.content) > 5000


def test_create_asset_form_and_stale_rights_conflict(clean_db):
    c = client()
    response = c.post(
        "/app/assets/new",
        data={
            "name": "新素材",
            "kind": "图片",
            "thumb": "assets/cover-blank.svg",
            "source_note": "测试",
            "evidence_title": "授权书",
            "document_version": "v1",
            "page": "1",
            "quote": "授权官网使用。",
            "full_text": "授权官网使用。",
            "expiry": "2027-12-31",
            "channels": ["web"],
            "credit": "测试作者",
            "territory": "中国大陆",
            "restrictions": "",
            "ambiguity_note": "",
            "term_confirmed": "1",
            "evidence_confirmed": "1",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith("/app/assets/AST-007")
    detail = c.get(location)
    assert detail.status_code == 200
    assert "新素材" in detail.text

    conflict = c.post(
        "/app/assets/AST-001/rights",
        data={
            "base_revision": "1",
            "name": "覆盖",
            "kind": "图片",
            "source_note": "",
            "expiry": "",
            "channels": ["web"],
            "credit": "",
            "territory": "",
            "restrictions": "",
            "ambiguity_note": "",
            "evidence_id": "EV-001",
            "status": "confirmed",
        },
    )
    assert conflict.status_code == 409
    assert "刚被改过" in conflict.text
    assert db.get_asset("AST-001")["name"] == "雾港主视觉"


def test_plan_save_and_recheck(clean_db):
    c = client()
    stale = c.post(
        "/app/plans/plan-mist-2026",
        data={
            "base_revision": "3",
            "name": "旧计划",
            "release_date": "2026-12-20",
            "owner": "林岚",
            "cell": ["AST-001|web"],
        },
    )
    assert stale.status_code == 409

    saved = c.post(
        "/app/plans/plan-mist-2026",
        data={
            "base_revision": "4",
            "name": "只发官网",
            "release_date": "2026-12-20",
            "owner": "林岚",
            "notes": "测试计划",
            "cell": ["AST-001|web"],
        },
        follow_redirects=False,
    )
    assert saved.status_code == 303
    ctx = db.dashboard_data("plan-mist-2026")
    assert ctx["plan"]["revision"] == 5
    assert ctx["counts"]["planned"] == 1

    checked = c.post("/app/plans/plan-mist-2026/check", follow_redirects=False)
    assert checked.status_code == 303
    assert checked.headers["location"].startswith("/app/checks/chk-")


def test_assistant_unconfigured_and_fake_draft(clean_db, tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "settings.json")
    monkeypatch.setattr(web, "settings_store", store)
    c = client()
    page = c.get("/app/assistant")
    assert page.status_code == 200
    assert "未配置" in page.text

    no_config = c.post("/app/assistant", data={"text": "原文不能丢"})
    assert no_config.status_code == 200
    assert "还没有保存完整的模型配置" in no_config.text
    assert "原文不能丢" in no_config.text

    store.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "build_model_client", lambda config: FakeModel())
    response = c.post("/app/assistant", data={"text": "授权原文"})
    assert response.status_code == 200
    assert "待确认" in response.text
    assert "把候选填进新建素材表单" in response.text
    match = re.search(r"/app/assistant/apply/([0-9a-z-]+)", response.text)
    assert match
    applied = c.get(match.group(0), follow_redirects=False)
    assert applied.status_code == 303
    form = c.get(applied.headers["location"])
    assert form.status_code == 200
    assert "雾港主视觉（草稿）" in form.text
    assert "原文没有写限制" in form.text


def test_model_failure_keeps_text_and_no_draft(clean_db, tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "settings.json")
    store.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "settings_store", store)
    monkeypatch.setattr(web, "build_model_client", lambda config: FailingModel())
    c = client()
    response = c.post("/app/assistant", data={"text": "这段原文必须还在"})
    assert response.status_code == 200
    assert "模型请求超过 20 秒" in response.text
    assert "这段原文必须还在" in response.text
    assert "回填到表单" not in response.text


def test_settings_pages_and_404(clean_db, tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "settings.json")
    monkeypatch.setattr(web, "settings_store", store)
    c = client()
    assert c.get("/app/settings").status_code == 200
    assert c.get("/app/me").status_code == 200
    assert c.get("/app/legacy").status_code == 200
    assert c.get("/help").status_code == 200
    assert c.get("/no-such-page").status_code == 404
    assert "不在档案夹里" in c.get("/no-such-page").text
    assert c.get("/health").json()["version"] == PRODUCT["version"]


def test_settings_save_banner_and_refresh(clean_db, tmp_path, monkeypatch):
    store = SettingsStore(tmp_path / "settings.json")
    monkeypatch.setattr(web, "settings_store", store)
    c = client()
    response = c.post(
        "/app/settings",
        data={"display_name": "小米", "unit": "渠道"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/app/settings?saved=1"

    saved = c.get("/app/settings?saved=1")
    assert "设置已保存。" in saved.text
    assert 'value="小米"' in saved.text
    assert 'value="渠道"' in saved.text

    refreshed = c.get("/app/settings")
    assert "设置已保存。" not in refreshed.text
    assert 'value="小米"' in refreshed.text
    assert 'value="渠道"' in refreshed.text
