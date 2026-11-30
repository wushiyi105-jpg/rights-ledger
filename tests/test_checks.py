from datetime import date

from rights_ledger.domain.checks import (
    build_matrix,
    count_cells,
    evaluate,
    rows_by_asset,
    summary_for,
)
from rights_ledger.domain.errors import RevisionConflict

RELEASE = date(2026, 12, 20)


def term(**overrides):
    base = {
        "status": "confirmed",
        "evidence_id": "EV-001",
        "evidence_status": "confirmed",
        "allowed_channels": ["web", "social", "print"],
        "ambiguity_note": "",
        "credit": "摄影 阿岚",
        "expiry": "2027-12-31",
    }
    base.update(overrides)
    return base


def test_evaluate_ok_and_expiry_equal_is_still_valid():
    status, reason = evaluate(term(expiry="2026-12-20"), "web", RELEASE)
    assert status == "ok"
    assert "期限" in reason


def test_expired_and_wrong_channel_are_both_reported():
    status, reason = evaluate(term(expiry="2026-11-15", allowed_channels=["social"]), "print", RELEASE)
    assert status == "exceeded"
    assert "2026-11-15 到期" in reason
    assert "未授权「印刷物料」" in reason


def test_missing_evidence_status_ambiguity_and_credit_go_to_review():
    assert evaluate(None, "web", RELEASE)[0] == "review"
    assert "条款" in evaluate(term(status="needs_review"), "web", RELEASE)[1]
    assert "缺少授权证据" in evaluate(term(evidence_id=""), "web", RELEASE)[1]
    assert "待核实" in evaluate(term(evidence_status="needs_review"), "web", RELEASE)[1]
    assert "模糊范围" in evaluate(term(ambiguity_note="品牌传播是否包含 EDM"), "web", RELEASE)[1]
    assert "署名" in evaluate(term(credit=""), "web", RELEASE)[1]


def test_unknown_channel_is_review_not_guessed():
    status, reason = evaluate(term(), "billboard", RELEASE)
    assert status == "review"
    assert "未知渠道" in reason


def test_matrix_counts_and_exceptions():
    assets = [
        {"id": "AST-001", "name": "主视觉", "kind": "图片", "thumb": "x"},
        {"id": "AST-002", "name": "预告", "kind": "视频", "thumb": "x"},
    ]
    terms = {
        "AST-001": term(),
        "AST-002": term(expiry="2026-11-15", allowed_channels=["print"]),
    }
    items = [
        {"asset_id": "AST-001", "channel": "web", "placement": "首屏"},
        {"asset_id": "AST-002", "channel": "web", "placement": "预告"},
        {"asset_id": "AST-002", "channel": "print", "placement": "海报"},
    ]
    cells = build_matrix(assets, terms, items, RELEASE)
    assert len(cells) == 8
    counts = count_cells(cells)
    assert counts["planned"] == 3
    assert counts["ok"] == 1
    assert counts["exceeded"] == 2
    assert counts["review"] == 0
    assert counts["unplanned"] == 5
    assert "2 项超出" in summary_for(counts)
    rows = rows_by_asset(assets, cells)
    assert len(rows) == 2
    assert all(len(row["cells"]) == 4 for row in rows)


def test_conflict_carries_current_revision():
    exc = RevisionConflict("旧页面", 7)
    assert exc.current_revision == 7
    assert "旧页面" in str(exc)
