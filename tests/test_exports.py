import csv
import io
import json
import zipfile

from rights_ledger.adapters import db
from rights_ledger.domain.exports import (
    asset_register_csv,
    check_csv,
    check_markdown,
    deterministic_manifest,
    evidence_index_csv,
    export_bundle,
    zip_pack,
)


def _snapshot(clean_db):
    return db.get_check("chk-mist-v4")["snapshot"]


def _rows(text):
    return list(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))


def test_check_csv_has_all_24_cells_and_bom(clean_db):
    text = check_csv(_snapshot(clean_db))
    assert text.startswith("\ufeff")
    rows = _rows(text)
    assert len(rows) == 24
    one = next(row for row in rows if row["asset_id"] == "AST-005" and row["channel"] == "print")
    assert one["status"] == "exceeded"
    assert "2026-11-15" in one["reason"]


def test_markdown_lists_planned_items_and_unplanned_count(clean_db):
    text = check_markdown(_snapshot(clean_db))
    assert "「雾港」冬季发布" in text
    assert "15 项计划" in text
    assert "| 旧版票根插画 | 印刷物料 |" in text
    assert "9 格未排" in text
    assert "待核实" in text


def test_asset_register_and_evidence_index_include_missing_evidence(clean_db):
    snapshot = _snapshot(clean_db)
    assets = _rows(asset_register_csv(snapshot))
    assert len(assets) == 6
    ast4 = next(row for row in assets if row["asset_id"] == "AST-004")
    assert ast4["term_status"] == "待核实"
    assert ast4["evidence_count"] == "0"
    evidence = _rows(evidence_index_csv(snapshot))
    assert len(evidence) == 6
    missing = next(row for row in evidence if row["asset_id"] == "AST-004")
    assert missing["status"] == "缺证据"


def test_zip_is_byte_stable_and_manifest_matches(clean_db):
    snapshot = _snapshot(clean_db)
    first = zip_pack(snapshot)
    second = zip_pack(snapshot)
    assert first == second
    with zipfile.ZipFile(io.BytesIO(first)) as archive:
        names = set(archive.namelist())
        assert {
            "release-check.csv",
            "release-check.md",
            "asset-register.csv",
            "evidence-index.csv",
            "manifest.json",
        } <= names
        assert "evidence/EV-001_授权确认函_v1.txt" in names
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["counts"]["planned"] == 15
        for item in manifest["files"]:
            assert len(archive.read(item["path"])) == item["bytes"]


def test_export_bundle_and_deterministic_manifest(clean_db):
    snapshot = _snapshot(clean_db)
    files = export_bundle(snapshot)
    assert set(files) == {
        "release-check.csv",
        "release-check.md",
        "asset-register.csv",
        "evidence-index.csv",
        "evidence-pack.zip",
    }
    manifest = json.loads(deterministic_manifest(snapshot, files))
    assert manifest["check_id"] == "chk-mist-v4"
    assert "no wall-clock timestamp" in manifest["generated_from"]
    assert len(manifest["files"]) == 5
