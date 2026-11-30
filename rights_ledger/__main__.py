"""CLI entry: python -m rights_ledger web / demo / export / doctor."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import typer
import uvicorn

from rights_ledger.adapters import db
from rights_ledger.adapters.db import init_db
from rights_ledger.app.service import dashboard, export_files
from rights_ledger.domain.exports import deterministic_manifest
from rights_ledger.iface.settings_store import SettingsStore

app = typer.Typer(help="Rights Ledger：发布权利档案夹")


@app.command()
def web(host: str = "127.0.0.1", port: int = 8000) -> None:
    """启动 Web 工作台。"""
    init_db()
    uvicorn.run("rights_ledger.iface.web:app", host=host, port=port, reload=False)


@app.command()
def seed() -> None:
    """创建/迁移数据库并写入六个素材的样例档案。"""
    init_db()
    typer.echo("seeded: 6 assets, 15 planned cells, release-check chk-mist-v4")


@app.command()
def demo(json_out: bool = False) -> None:
    """用内置发布计划跑一次核验，输出摘要。"""
    init_db()
    ctx = dashboard("plan-mist-2026")
    if json_out:
        typer.echo(json.dumps(ctx, ensure_ascii=False, indent=2, default=str))
        return
    if not ctx.get("plan"):
        typer.echo("没有发布计划")
        return
    typer.echo(ctx["plan"]["name"])
    typer.echo(ctx["latest_check"]["summary"] if ctx.get("latest_check") else "尚未核验")
    for cell in ctx.get("exceptions", []):
        typer.echo(f"- {cell['asset_name']} / {cell['channel_label']}：{cell['reason']}")


@app.command()
def export(out: Path = typer.Option(Path("examples"), help="导出目录")) -> None:
    """导出真实核验 CSV/Markdown 和证据包，并验证两次导出一致。"""
    init_db()
    checks = db.list_checks()
    check_id = checks[0]["id"] if checks else db.create_check("plan-mist-2026")
    snapshot, files = export_files(check_id)
    out.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (out / name).write_bytes(content)
    second = export_files(check_id)[1]
    mismatched = [name for name in files if files[name] != second.get(name)]
    if mismatched:
        raise typer.Exit(code=1)
    (out / "determinism.json").write_text(deterministic_manifest(snapshot, files), encoding="utf-8")
    typer.echo(f"exported {len(files)} files to {out}")
    for name, content in sorted(files.items()):
        typer.echo(f"{name}: {len(content)} bytes sha256={hashlib.sha256(content).hexdigest()}")


@app.command()
def doctor() -> None:
    """检查数据库、样例档案和模型配置状态。"""
    init_db()
    ctx = dashboard()
    settings = SettingsStore(db.SETTINGS_PATH).ai_view()
    typer.echo(f"database: {db.DB_PATH}")
    typer.echo(f"assets: {len(ctx.get('assets', []))}")
    typer.echo(f"plan: {ctx.get('plan', {}).get('name', 'missing') if ctx.get('plan') else 'missing'}")
    typer.echo(f"cells: {len(ctx.get('cells', []))}")
    typer.echo(f"model configured: {settings['configured']} / verified: {settings['verified']}")
    if not ctx.get("plan"):
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
