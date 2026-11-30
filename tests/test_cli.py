import json

from typer.testing import CliRunner

from rights_ledger.__main__ import app


def test_demo_doctor_and_export(clean_db, tmp_path):
    runner = CliRunner()
    demo = runner.invoke(app, ["demo"])
    assert demo.exit_code == 0
    assert "15 项计划" in demo.stdout
    assert "旧版票根插画" in demo.stdout

    doctor = runner.invoke(app, ["doctor"])
    assert doctor.exit_code == 0
    assert "assets: 6" in doctor.stdout
    assert "cells: 24" in doctor.stdout

    out = tmp_path / "examples"
    exported = runner.invoke(app, ["export", "--out", str(out)])
    assert exported.exit_code == 0
    names = {path.name for path in out.iterdir()}
    assert {
        "release-check.csv",
        "release-check.md",
        "asset-register.csv",
        "evidence-index.csv",
        "evidence-pack.zip",
        "determinism.json",
    } <= names
    manifest = json.loads((out / "determinism.json").read_text("utf-8"))
    assert manifest["check_id"] == "chk-mist-v4"
    assert len(manifest["files"]) == 5
