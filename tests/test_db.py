import pytest

from rights_ledger.adapters import db
from rights_ledger.domain.errors import DomainError, RevisionConflict


def test_seed_archive_plan_and_legacy_records(clean_db):
    ctx = db.dashboard_data("plan-mist-2026")
    assert len(ctx["assets"]) == 6
    assert len(ctx["cells"]) == 24
    assert ctx["counts"] == {"planned": 15, "ok": 10, "exceeded": 2, "review": 3, "unplanned": 9}
    assert ctx["plan"]["revision"] == 4
    assert ctx["latest_check"]["id"] == "chk-mist-v4"
    assert isinstance(db.legacy_records(), list)


def test_missing_evidence_and_channel_use_are_explicit(clean_db):
    ast4 = db.get_asset("AST-004")
    assert ast4["term"]["evidence_id"] == ""
    assert ast4["term"]["status"] == "needs_review"
    assert {use["channel_label"] for use in ast4["uses"]} == {"官网", "社交媒体", "邮件"}
    assert all(use["status"] == "review" for use in ast4["uses"])
    ast6 = db.get_asset("AST-006")
    print_use = next(use for use in ast6["uses"] if use["channel"] == "print")
    assert print_use["status"] == "exceeded"
    assert "印刷物料" in print_use["reason"]


def test_create_asset_writes_evidence_and_term(clean_db):
    asset_id = db.create_asset(
        {
            "name": "海边录音",
            "kind": "音乐",
            "thumb": "assets/cover-tide.svg",
            "source_note": "录音：阿潮 · 2026-11-30",
            "evidence_title": "录音授权邮件",
            "document_version": "2026-11-30 / v1",
            "page": "1",
            "quote": "授权官网与社媒使用，署名 阿潮。",
            "full_text": "授权官网与社媒使用，署名 阿潮。",
            "expiry": "2027-11-30",
            "allowed_channels": ["web", "social"],
            "credit": "录音 阿潮",
            "territory": "中国大陆",
            "restrictions": "不得用于广告。",
            "ambiguity_note": "",
            "term_status": "confirmed",
            "evidence_status": "confirmed",
        }
    )
    assert asset_id == "AST-007"
    asset = db.get_asset(asset_id)
    assert asset["term"]["evidence_id"] == "EV-004"
    assert asset["term"]["status"] == "confirmed"
    assert asset["evidence"][0]["sha256"]
    assert asset["term"]["allowed_channels"] == ["web", "social"]


def test_create_asset_requires_a_channel(clean_db):
    with pytest.raises(DomainError, match="渠道"):
        db.create_asset({"name": "无渠道", "allowed_channels": [], "term_status": "confirmed"})


def test_term_revision_conflict_does_not_overwrite(clean_db):
    with pytest.raises(RevisionConflict) as exc:
        db.update_term(
            "AST-001",
            1,
            name="改坏",
            kind="图片",
            source_note="",
            expiry="",
            allowed_channels=["web"],
            credit="",
            territory="",
            restrictions="",
            ambiguity_note="",
            status="confirmed",
            evidence_id="EV-001",
        )
    assert exc.value.current_revision == 2
    assert db.get_asset("AST-001")["name"] == "雾港主视觉"


def test_save_plan_increments_revision_and_new_check(clean_db):
    revision = db.save_plan("plan-mist-2026", 4, "只发官网", "2026-12-20", "林岚", "", [("AST-001", "web")])
    assert revision == 5
    ctx = db.dashboard_data("plan-mist-2026")
    assert ctx["plan"]["status"] == "draft"
    assert ctx["counts"]["planned"] == 1
    check_id = db.create_check("plan-mist-2026")
    result = db.get_check(check_id)
    assert result["plan_revision"] == 5
    assert result["counts"]["planned"] == 1
    assert result["status"] == "ok"


def test_save_plan_rejects_stale_revision(clean_db):
    with pytest.raises(RevisionConflict):
        db.save_plan("plan-mist-2026", 3, "旧版", "2026-12-20", "", "", [("AST-001", "web")])
