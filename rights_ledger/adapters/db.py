"""SQLite adapter for the rights archive and release-check workbench."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    func,
    inspect,
    select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from rights_ledger.domain.checks import (
    CHANNELS,
    build_matrix,
    count_cells,
    rows_by_asset,
    summary_for,
)
from rights_ledger.domain.errors import DomainError, NotFound, RevisionConflict

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.getenv("RIGHTS_LEDGER_DB", str(ROOT / "data" / "rights-ledger.db")))
EVIDENCE_DIR = ROOT / "evidence"
SETTINGS_PATH = Path(os.getenv("RIGHTS_LEDGER_SETTINGS", str(ROOT / "data" / "settings.json")))


class Base(DeclarativeBase):
    pass


class Record(Base):
    """The v0.1.1 generic record table. It stays readable after migration."""

    __tablename__ = "records"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    kind: Mapped[str] = mapped_column(String(48), index=True)
    status: Mapped[str] = mapped_column(String(16), default="ok")
    fields: Mapped[dict[str, Any]] = mapped_column(JSON)
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Asset(Base):
    __tablename__ = "assets"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    thumb: Mapped[str] = mapped_column(String(160), default="assets/cover-blank.svg")
    source_note: Mapped[str] = mapped_column(String(240), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class RightsEvidence(Base):
    __tablename__ = "rights_evidence"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    document_version: Mapped[str] = mapped_column(String(80), default="")
    page: Mapped[str] = mapped_column(String(24), default="")
    quote: Mapped[str] = mapped_column(Text, default="")
    full_text: Mapped[str] = mapped_column(Text, default="")
    original_filename: Mapped[str] = mapped_column(String(200), default="")
    sha256: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(16), default="confirmed")
    captured_at: Mapped[str] = mapped_column(String(40), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class RightsTerm(Base):
    __tablename__ = "rights_terms"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), unique=True, index=True)
    evidence_id: Mapped[str | None] = mapped_column(ForeignKey("rights_evidence.id"), nullable=True)
    license_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    allowed_channels: Mapped[list[str]] = mapped_column(JSON, default=list)
    credit: Mapped[str] = mapped_column(String(160), default="")
    territory: Mapped[str] = mapped_column(String(120), default="")
    restrictions: Mapped[str] = mapped_column(Text, default="")
    ambiguity_note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="confirmed")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class ReleasePlan(Base):
    __tablename__ = "release_plans"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    release_date: Mapped[date] = mapped_column(Date, nullable=False)
    owner: Mapped[str] = mapped_column(String(80), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PlanItem(Base):
    __tablename__ = "plan_items"
    __table_args__ = (UniqueConstraint("plan_id", "asset_id", "channel", name="uq_plan_asset_channel"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("release_plans.id"), index=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), index=True)
    channel: Mapped[str] = mapped_column(String(16), index=True)
    placement: Mapped[str] = mapped_column(String(160), default="本次计划")


class ReleaseCheck(Base):
    __tablename__ = "release_checks"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("release_plans.id"), index=True)
    plan_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    checked_at: Mapped[str] = mapped_column(String(40), default="")
    status: Mapped[str] = mapped_column(String(16), default="partial")
    summary: Mapped[str] = mapped_column(Text, default="")
    counts: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class AssistantDraft(Base):
    __tablename__ = "assistant_drafts"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


DB_PATH.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{DB_PATH}", future=True, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


def init_db() -> None:
    """Upgrade an empty, legacy, or current database through Alembic, then seed."""
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{DB_PATH}")
    tables = set(inspect(engine).get_table_names())
    if not tables:
        command.upgrade(cfg, "head")
    elif "alembic_version" not in tables:
        if "records" in tables:
            command.stamp(cfg, "0001")
        command.upgrade(cfg, "head")
    else:
        command.upgrade(cfg, "head")
    seed_database()


def _evidence_text(filename: str) -> str:
    return (EVIDENCE_DIR / filename).read_text(encoding="utf-8")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def seed_database() -> None:
    """Create the six-asset archive and the current release plan once."""
    with SessionLocal.begin() as db:
        if db.scalar(select(func.count()).select_from(Asset)):
            _ensure_seed_check(db)
            return

        assets = [
            Asset(
                id="AST-001",
                name="雾港主视觉",
                kind="图片",
                thumb="assets/cover-mist.svg",
                source_note="摄影：阿岚 · 2026-02-28 · 雾港三号仓库",
            ),
            Asset(
                id="AST-002",
                name="《夜航》15 秒预告片",
                kind="视频",
                thumb="assets/cover-flight.svg",
                source_note="剪辑：小何 · 2026-01-18 · 成片 1920×1080",
            ),
            Asset(
                id="AST-003",
                name="山海标题体",
                kind="字体",
                thumb="assets/cover-type.svg",
                source_note="山海字库 · 2025-08 · 常规/粗体",
            ),
            Asset(
                id="AST-004",
                name="潮声环境音",
                kind="音乐",
                thumb="assets/cover-tide.svg",
                source_note="来源待补 · 授权邮件未附文件",
            ),
            Asset(
                id="AST-005",
                name="旧版票根插画",
                kind="插画",
                thumb="assets/cover-ticket.svg",
                source_note="插画：阿青 · 2025-11-10 · 仅印刷随附",
            ),
            Asset(
                id="AST-006",
                name="社媒图标组",
                kind="图标",
                thumb="assets/cover-icons.svg",
                source_note="小满图标库 · 2026-05-20 · 24 枚矢量图标",
            ),
        ]
        db.add_all(assets)
        db.flush()

        evidence_specs = [
            {
                "id": "EV-001",
                "asset_id": "AST-001",
                "title": "授权确认函",
                "document_version": "2026-03-12 / v1",
                "page": "2",
                "filename": "EV-001_授权确认函_v1.txt",
                "quote": "授权渠道：官网、社交媒体、印刷物料。\n授权期限：自 2026-03-12 起至 2027-12-31 止。\n署名要求：摄影 阿岚。",
                "captured_at": "2026-11-28T16:20:00+08:00",
            },
            {
                "id": "EV-002",
                "asset_id": "AST-002",
                "title": "视频素材授权单",
                "document_version": "2026-01-18 / v2",
                "page": "1",
                "filename": "EV-002_视频授权单_v2.txt",
                "quote": "自 2026-01-18 起至 2026-12-31 止。到期后如需继续投放，应重新取得书面许可。",
                "captured_at": "2026-11-28T16:24:00+08:00",
            },
            {
                "id": "EV-003",
                "asset_id": "AST-003",
                "title": "字库授权书",
                "document_version": "2025-08 / v1",
                "page": "3",
                "filename": "EV-003_字库授权书_v1.txt",
                "quote": "授权渠道：官网、印刷物料、社交媒体。",
                "captured_at": "2026-11-28T16:28:00+08:00",
            },
            {
                "id": "EV-005",
                "asset_id": "AST-005",
                "title": "插画买断协议",
                "document_version": "2025-11-10 / v1",
                "page": "1",
                "filename": "EV-005_插画买断协议_v1.txt",
                "quote": "仅限印刷品随附使用；不得用于官网、社交媒体或邮件投放。",
                "captured_at": "2026-11-28T16:32:00+08:00",
            },
            {
                "id": "EV-006",
                "asset_id": "AST-006",
                "title": "图标订阅条款",
                "document_version": "2026-05-20 / v1",
                "page": "2",
                "filename": "EV-006_图标订阅条款_v1.txt",
                "quote": "可用于网站与社交媒体。不得用于印刷品、线下广告、商品包装或转售。",
                "captured_at": "2026-11-28T16:36:00+08:00",
            },
        ]
        evidence: dict[str, RightsEvidence] = {}
        for spec in evidence_specs:
            full_text = _evidence_text(spec["filename"])
            item = RightsEvidence(
                id=spec["id"],
                asset_id=spec["asset_id"],
                title=spec["title"],
                document_version=spec["document_version"],
                page=spec["page"],
                quote=spec["quote"],
                full_text=full_text,
                original_filename=spec["filename"],
                sha256=_sha(full_text),
                status="confirmed",
                captured_at=spec["captured_at"],
            )
            evidence[item.id] = item
        db.add_all(evidence.values())
        db.flush()

        terms = [
            RightsTerm(
                id="TRM-001",
                asset_id="AST-001",
                evidence_id="EV-001",
                license_start=date(2026, 3, 12),
                expiry=date(2027, 12, 31),
                allowed_channels=["web", "social", "print"],
                credit="摄影 阿岚",
                territory="中国大陆",
                restrictions="不得裁切人物面部；印刷分辨率不低于 300dpi。",
                status="confirmed",
                revision=2,
            ),
            RightsTerm(
                id="TRM-002",
                asset_id="AST-002",
                evidence_id="EV-002",
                license_start=date(2026, 1, 18),
                expiry=date(2026, 12, 31),
                allowed_channels=["web", "social"],
                credit="剪辑 小何",
                territory="中国大陆",
                restrictions="不得修改人物台词；不得作为付费内容单独出售。",
                status="confirmed",
                revision=1,
            ),
            RightsTerm(
                id="TRM-003",
                asset_id="AST-003",
                evidence_id="EV-003",
                license_start=None,
                expiry=None,
                allowed_channels=["web", "social", "print"],
                credit="山海字库",
                territory="全球",
                restrictions="不得单独销售字体文件；不得修改字形后以新字库名义发布。",
                status="confirmed",
                revision=1,
            ),
            RightsTerm(
                id="TRM-004",
                asset_id="AST-004",
                evidence_id=None,
                license_start=None,
                expiry=date(2027, 3, 31),
                allowed_channels=["web", "social", "email"],
                credit="潮声工作室",
                territory="中国大陆",
                restrictions="授权邮件只写「品牌相关传播」，未附原件。",
                ambiguity_note="品牌相关传播是否包含邮件 EDM，邮件中未说明。",
                status="needs_review",
                revision=1,
            ),
            RightsTerm(
                id="TRM-005",
                asset_id="AST-005",
                evidence_id="EV-005",
                license_start=date(2025, 11, 10),
                expiry=date(2026, 11, 15),
                allowed_channels=["print"],
                credit="插画 阿青",
                territory="中国大陆",
                restrictions="仅印刷品随附；不得改变人物姿态。",
                status="confirmed",
                revision=1,
            ),
            RightsTerm(
                id="TRM-006",
                asset_id="AST-006",
                evidence_id="EV-006",
                license_start=date(2026, 5, 20),
                expiry=date(2028, 6, 30),
                allowed_channels=["web", "social"],
                credit="图标 小满",
                territory="全球",
                restrictions="不得用于印刷品、线下广告、商品包装或转售。",
                status="confirmed",
                revision=1,
            ),
        ]
        db.add_all(terms)
        db.flush()

        plan = ReleasePlan(
            id="plan-mist-2026",
            name="「雾港」冬季发布 · 官网、社媒与印刷",
            release_date=date(2026, 12, 20),
            owner="品牌组 / 林岚",
            notes="发布前 3 天冻结素材；印刷文件 12/12 送厂，邮件仅发已订阅客户。",
            revision=4,
            status="checked",
        )
        db.add(plan)
        db.flush()
        placements = {
            ("AST-001", "web"): "官网首屏",
            ("AST-001", "social"): "小红书封面",
            ("AST-001", "print"): "海报主图",
            ("AST-002", "web"): "官网预告片",
            ("AST-002", "social"): "视频号",
            ("AST-003", "web"): "官网标题",
            ("AST-003", "social"): "社媒标题",
            ("AST-003", "print"): "印刷标题",
            ("AST-004", "web"): "官网环境音",
            ("AST-004", "social"): "短片配乐",
            ("AST-004", "email"): "EDM 背景音",
            ("AST-005", "print"): "票根插画",
            ("AST-006", "web"): "导航图标",
            ("AST-006", "social"): "社媒图标",
            ("AST-006", "print"): "印刷图标",
        }
        db.add_all(
            [
                PlanItem(plan_id=plan.id, asset_id=asset_id, channel=channel, placement=placement)
                for (asset_id, channel), placement in placements.items()
            ]
        )
        db.flush()
        _ensure_seed_check(db)


def _ensure_seed_check(db: Session) -> None:
    if db.scalar(select(func.count()).select_from(ReleaseCheck)):
        return
    plan = db.scalar(select(ReleasePlan).order_by(ReleasePlan.created_at))
    if plan is None:
        return
    assets = db.scalars(select(Asset).order_by(Asset.id)).all()
    if not assets:
        return
    terms: dict[str, dict[str, Any]] = {}
    for asset in assets:
        term = db.scalar(select(RightsTerm).where(RightsTerm.asset_id == asset.id))
        if term is not None:
            evidence = db.get(RightsEvidence, term.evidence_id) if term.evidence_id else None
            terms[asset.id] = _term_dict(term, evidence)
    items = [
        {"asset_id": item.asset_id, "channel": item.channel, "placement": item.placement}
        for item in db.scalars(select(PlanItem).where(PlanItem.plan_id == plan.id)).all()
    ]
    asset_payload = [_asset_payload(asset, terms.get(asset.id), db) for asset in assets]
    cells = build_matrix(asset_payload, terms, items, plan.release_date)
    counts = count_cells(cells)
    snapshot = _make_snapshot("chk-mist-v4", plan, asset_payload, cells, counts, checked_at="2026-11-30T09:10:00+08:00")
    db.add(
        ReleaseCheck(
            id=snapshot["check_id"],
            plan_id=plan.id,
            plan_revision=plan.revision,
            checked_at=snapshot["checked_at"],
            status="partial",
            summary=snapshot["summary"],
            counts=counts,
            snapshot=snapshot,
        )
    )
    plan.status = "checked"


def _term_dict(term: RightsTerm, evidence: RightsEvidence | None) -> dict[str, Any]:
    return {
        "id": term.id,
        "asset_id": term.asset_id,
        "evidence_id": term.evidence_id or "",
        "evidence_title": evidence.title if evidence else "",
        "document_version": evidence.document_version if evidence else "",
        "page": evidence.page if evidence else "",
        "evidence_status": evidence.status if evidence else "missing",
        "license_start": term.license_start.isoformat() if term.license_start else "",
        "expiry": term.expiry.isoformat() if term.expiry else "",
        "allowed_channels": list(term.allowed_channels or []),
        "credit": term.credit,
        "territory": term.territory,
        "restrictions": term.restrictions,
        "ambiguity_note": term.ambiguity_note,
        "status": term.status,
        "revision": term.revision,
    }


def _evidence_dict(evidence: RightsEvidence) -> dict[str, Any]:
    return {
        "id": evidence.id,
        "asset_id": evidence.asset_id,
        "title": evidence.title,
        "document_version": evidence.document_version,
        "page": evidence.page,
        "quote": evidence.quote,
        "full_text": evidence.full_text,
        "original_filename": evidence.original_filename,
        "sha256": evidence.sha256,
        "status": evidence.status,
        "captured_at": evidence.captured_at,
    }


def _asset_payload(asset: Asset, term: dict[str, Any] | None, db: Session) -> dict[str, Any]:
    evidence = db.scalars(
        select(RightsEvidence).where(RightsEvidence.asset_id == asset.id).order_by(RightsEvidence.id)
    ).all()
    return {
        "id": asset.id,
        "name": asset.name,
        "kind": asset.kind,
        "thumb": asset.thumb,
        "source_note": asset.source_note,
        "term": term or {},
        "evidence": [_evidence_dict(item) for item in evidence],
    }


def _plan_dict(plan: ReleasePlan) -> dict[str, Any]:
    return {
        "id": plan.id,
        "name": plan.name,
        "release_date": plan.release_date.isoformat(),
        "owner": plan.owner,
        "notes": plan.notes,
        "revision": plan.revision,
        "status": plan.status,
    }


def _check_meta(check: ReleaseCheck) -> dict[str, Any]:
    return {
        "id": check.id,
        "plan_id": check.plan_id,
        "plan_revision": check.plan_revision,
        "checked_at": check.checked_at,
        "status": check.status,
        "summary": check.summary,
        "counts": check.counts,
    }


def _make_snapshot(
    check_id: str,
    plan: ReleasePlan,
    assets: list[dict[str, Any]],
    cells: list[dict[str, Any]],
    counts: dict[str, int],
    checked_at: str,
) -> dict[str, Any]:
    return {
        "check_id": check_id,
        "checked_at": checked_at,
        "plan": _plan_dict(plan),
        "assets": assets,
        "cells": cells,
        "counts": counts,
        "summary": summary_for(counts),
    }


def dashboard_data(plan_id: str | None = None) -> dict[str, Any]:
    with SessionLocal() as db:
        plan = (
            db.get(ReleasePlan, plan_id) if plan_id else db.scalar(select(ReleasePlan).order_by(ReleasePlan.created_at))
        )
        if plan is None:
            return {
                "plan": None,
                "assets": [],
                "terms": {},
                "items": [],
                "cells": [],
                "counts": count_cells([]),
                "rows": [],
                "exceptions": [],
                "latest_check": None,
            }
        assets = db.scalars(select(Asset).order_by(Asset.id)).all()
        terms: dict[str, dict[str, Any]] = {}
        for asset in assets:
            term = db.scalar(select(RightsTerm).where(RightsTerm.asset_id == asset.id))
            if term is not None:
                evidence = db.get(RightsEvidence, term.evidence_id) if term.evidence_id else None
                terms[asset.id] = _term_dict(term, evidence)
        items = [
            {"asset_id": item.asset_id, "channel": item.channel, "placement": item.placement}
            for item in db.scalars(select(PlanItem).where(PlanItem.plan_id == plan.id)).all()
        ]
        asset_payload = [_asset_payload(asset, terms.get(asset.id), db) for asset in assets]
        cells = build_matrix(asset_payload, terms, items, plan.release_date)
        counts = count_cells(cells)
        latest = db.scalar(
            select(ReleaseCheck).where(ReleaseCheck.plan_id == plan.id).order_by(ReleaseCheck.checked_at.desc())
        )
        return {
            "plan": _plan_dict(plan),
            "assets": asset_payload,
            "terms": terms,
            "items": items,
            "cells": cells,
            "counts": counts,
            "rows": rows_by_asset(asset_payload, cells),
            "exceptions": [cell for cell in cells if cell["planned"] and cell["status"] != "ok"],
            "latest_check": _check_meta(latest) if latest else None,
        }


def get_asset(asset_id: str) -> dict[str, Any]:
    with SessionLocal() as db:
        asset = db.get(Asset, asset_id)
        if asset is None:
            raise NotFound("素材不存在")
        term = db.scalar(select(RightsTerm).where(RightsTerm.asset_id == asset_id))
        term_dict = None
        if term is not None:
            linked = db.get(RightsEvidence, term.evidence_id) if term.evidence_id else None
            term_dict = _term_dict(term, linked)
        payload = _asset_payload(asset, term_dict, db)
        uses = []
        for item in db.scalars(select(PlanItem).where(PlanItem.asset_id == asset_id)).all():
            plan = db.get(ReleasePlan, item.plan_id)
            if plan and plan.id == "plan-mist-2026" and term_dict:
                status, reason = _cell_status(term_dict, item.channel, plan.release_date)
                from rights_ledger.domain.checks import CHANNEL_LABELS, STATUS_LABELS

                uses.append(
                    {
                        "channel": item.channel,
                        "channel_label": CHANNEL_LABELS.get(item.channel, item.channel),
                        "placement": item.placement,
                        "status": status,
                        "status_label": STATUS_LABELS.get(status, status),
                        "reason": reason,
                        "plan_id": plan.id,
                    }
                )
        payload["uses"] = uses
        return payload


def _cell_status(term: dict[str, Any], channel: str, release_date: date) -> tuple[str, str]:
    from rights_ledger.domain.checks import evaluate

    return evaluate(term, channel, release_date)


def list_assets() -> list[dict[str, Any]]:
    with SessionLocal() as db:
        assets = db.scalars(select(Asset).order_by(Asset.id)).all()
        out = []
        for asset in assets:
            term = db.scalar(select(RightsTerm).where(RightsTerm.asset_id == asset.id))
            evidence = db.scalars(select(RightsEvidence).where(RightsEvidence.asset_id == asset.id)).all()
            term_dict = None
            if term is not None:
                linked = db.get(RightsEvidence, term.evidence_id) if term.evidence_id else None
                term_dict = _term_dict(term, linked)
            out.append(
                {
                    "id": asset.id,
                    "name": asset.name,
                    "kind": asset.kind,
                    "thumb": asset.thumb,
                    "source_note": asset.source_note,
                    "term": term_dict,
                    "evidence_count": len(evidence),
                }
            )
        return out


def get_evidence(evidence_id: str) -> dict[str, Any]:
    with SessionLocal() as db:
        item = db.get(RightsEvidence, evidence_id)
        if item is None:
            raise NotFound("授权证据不存在")
        asset = db.get(Asset, item.asset_id)
        payload = _evidence_dict(item)
        payload["asset_name"] = asset.name if asset else ""
        return payload


def get_check(check_id: str) -> dict[str, Any]:
    with SessionLocal() as db:
        item = db.get(ReleaseCheck, check_id)
        if item is None:
            raise NotFound("核验记录不存在")
        return {**_check_meta(item), "snapshot": item.snapshot}


def list_checks(limit: int = 30) -> list[dict[str, Any]]:
    with SessionLocal() as db:
        rows = db.scalars(select(ReleaseCheck).order_by(ReleaseCheck.checked_at.desc()).limit(limit)).all()
        return [_check_meta(row) for row in rows]


def save_plan(
    plan_id: str, base_revision: int, name: str, release_date: str, owner: str, notes: str, cells: list[tuple[str, str]]
) -> int:
    with SessionLocal.begin() as db:
        plan = db.get(ReleasePlan, plan_id)
        if plan is None:
            raise NotFound("发布计划不存在")
        if plan.revision != base_revision:
            raise RevisionConflict("这个页面基于旧版本，服务器已有更新", plan.revision)
        if not name.strip():
            raise DomainError("计划名称不能为空")
        try:
            parsed_date = date.fromisoformat(release_date)
        except ValueError as exc:
            raise DomainError("发布日格式必须是 YYYY-MM-DD") from exc
        if not cells:
            raise DomainError("至少选择一格发布计划")
        valid_assets = {item.id for item in db.scalars(select(Asset)).all()}
        seen: set[tuple[str, str]] = set()
        old = {
            (item.asset_id, item.channel): item.placement
            for item in db.scalars(select(PlanItem).where(PlanItem.plan_id == plan_id)).all()
        }
        for asset_id, channel in cells:
            if asset_id not in valid_assets:
                raise DomainError(f"计划引用未知素材：{asset_id}")
            if channel not in CHANNELS:
                raise DomainError(f"计划引用未知渠道：{channel}")
            if (asset_id, channel) in seen:
                raise DomainError("同一素材与渠道不能重复排入计划")
            seen.add((asset_id, channel))
        for item in db.scalars(select(PlanItem).where(PlanItem.plan_id == plan_id)).all():
            db.delete(item)
        db.flush()
        for asset_id, channel in cells:
            db.add(
                PlanItem(
                    plan_id=plan_id,
                    asset_id=asset_id,
                    channel=channel,
                    placement=old.get((asset_id, channel), "本次计划"),
                )
            )
        plan.name = name.strip()[:160]
        plan.release_date = parsed_date
        plan.owner = owner.strip()[:80]
        plan.notes = notes.strip()[:2000]
        plan.revision += 1
        plan.status = "draft"
        db.flush()
        return plan.revision


def update_term(
    asset_id: str,
    base_revision: int,
    *,
    name: str,
    kind: str,
    source_note: str,
    expiry: str,
    allowed_channels: list[str],
    credit: str,
    territory: str,
    restrictions: str,
    ambiguity_note: str,
    status: str,
    evidence_id: str,
) -> int:
    with SessionLocal.begin() as db:
        asset = db.get(Asset, asset_id)
        if asset is None:
            raise NotFound("素材不存在")
        term = db.scalar(select(RightsTerm).where(RightsTerm.asset_id == asset_id))
        if term is None:
            raise NotFound("权利条件不存在")
        if term.revision != base_revision:
            raise RevisionConflict("权利条件已被其他页面更新", term.revision)
        if not name.strip():
            raise DomainError("素材名称不能为空")
        if status not in {"confirmed", "needs_review"}:
            raise DomainError("条款状态不合法")
        allowed = [channel for channel in allowed_channels if channel in CHANNELS]
        if not allowed:
            raise DomainError("至少选择一个授权渠道")
        try:
            expiry_date = date.fromisoformat(expiry) if expiry.strip() else None
        except ValueError as exc:
            raise DomainError("授权截止日格式必须是 YYYY-MM-DD") from exc
        evidence = db.get(RightsEvidence, evidence_id) if evidence_id else None
        if evidence is not None and evidence.asset_id != asset_id:
            raise DomainError("证据不属于这个素材")
        asset.name = name.strip()[:120]
        asset.kind = kind.strip()[:32] or asset.kind
        asset.source_note = source_note.strip()[:240]
        term.evidence_id = evidence.id if evidence else None
        term.expiry = expiry_date
        term.allowed_channels = allowed
        term.credit = credit.strip()[:160]
        term.territory = territory.strip()[:120]
        term.restrictions = restrictions.strip()[:2000]
        term.ambiguity_note = ambiguity_note.strip()[:2000]
        term.status = status
        term.revision += 1
        db.flush()
        return term.revision


def create_asset(payload: dict[str, Any]) -> str:
    with SessionLocal.begin() as db:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise DomainError("素材名称不能为空")
        kind = str(payload.get("kind") or "图片").strip()
        thumb = str(payload.get("thumb") or "assets/cover-blank.svg").strip()
        if not thumb.startswith("assets/"):
            thumb = "assets/cover-blank.svg"
        number = 1
        while db.get(Asset, f"AST-{number:03d}") is not None:
            number += 1
        asset_id = f"AST-{number:03d}"
        asset = Asset(
            id=asset_id,
            name=name[:120],
            kind=kind[:32],
            thumb=thumb,
            source_note=str(payload.get("source_note") or "").strip()[:240],
        )
        db.add(asset)
        db.flush()
        evidence_id = ""
        evidence_title = str(payload.get("evidence_title") or "").strip()
        quote = str(payload.get("quote") or "").strip()
        full_text = str(payload.get("full_text") or "").strip() or quote
        if evidence_title:
            evidence_number = 1
            while db.get(RightsEvidence, f"EV-{evidence_number:03d}") is not None:
                evidence_number += 1
            evidence_id = f"EV-{evidence_number:03d}"
            filename = f"{evidence_id}_{evidence_title[:40]}.txt"
            evidence = RightsEvidence(
                id=evidence_id,
                asset_id=asset_id,
                title=evidence_title[:160],
                document_version=str(payload.get("document_version") or "").strip()[:80],
                page=str(payload.get("page") or "").strip()[:24],
                quote=quote,
                full_text=full_text,
                original_filename=filename,
                sha256=_sha(full_text),
                status="confirmed" if payload.get("evidence_status") != "needs_review" else "needs_review",
                captured_at=datetime.now().astimezone().replace(microsecond=0).isoformat(),
            )
            db.add(evidence)
            db.flush()
        channels = payload.get("allowed_channels") or []
        if isinstance(channels, str):
            channels = [part.strip() for part in channels.replace("，", ",").split(",") if part.strip()]
        allowed = [channel for channel in channels if channel in CHANNELS]
        if not allowed:
            raise DomainError("至少选择一个授权渠道")
        try:
            expiry = (
                date.fromisoformat(str(payload.get("expiry")).strip())
                if str(payload.get("expiry") or "").strip()
                else None
            )
        except ValueError as exc:
            raise DomainError("授权截止日格式必须是 YYYY-MM-DD") from exc
        status = "confirmed" if evidence_id and payload.get("term_status") == "confirmed" else "needs_review"
        db.add(
            RightsTerm(
                id=f"TRM-{number:03d}",
                asset_id=asset_id,
                evidence_id=evidence_id or None,
                expiry=expiry,
                allowed_channels=allowed,
                credit=str(payload.get("credit") or "").strip()[:160],
                territory=str(payload.get("territory") or "").strip()[:120],
                restrictions=str(payload.get("restrictions") or "").strip()[:2000],
                ambiguity_note=str(payload.get("ambiguity_note") or "").strip()[:2000],
                status=status,
                revision=1,
            )
        )
        db.flush()
        return asset_id


def create_check(plan_id: str) -> str:
    with SessionLocal.begin() as db:
        plan = db.get(ReleasePlan, plan_id)
        if plan is None:
            raise NotFound("发布计划不存在")
        assets = db.scalars(select(Asset).order_by(Asset.id)).all()
        terms: dict[str, dict[str, Any]] = {}
        for asset in assets:
            term = db.scalar(select(RightsTerm).where(RightsTerm.asset_id == asset.id))
            if term is not None:
                evidence = db.get(RightsEvidence, term.evidence_id) if term.evidence_id else None
                terms[asset.id] = _term_dict(term, evidence)
        items = [
            {"asset_id": item.asset_id, "channel": item.channel, "placement": item.placement}
            for item in db.scalars(select(PlanItem).where(PlanItem.plan_id == plan_id)).all()
        ]
        if not items:
            raise DomainError("计划里没有发布项，不能核验")
        asset_payload = [_asset_payload(asset, terms.get(asset.id), db) for asset in assets]
        cells = build_matrix(asset_payload, terms, items, plan.release_date)
        counts = count_cells(cells)
        check_id = f"chk-{uuid4().hex[:10]}"
        checked_at = datetime.now().astimezone().replace(microsecond=0).isoformat()
        snapshot = _make_snapshot(check_id, plan, asset_payload, cells, counts, checked_at)
        db.add(
            ReleaseCheck(
                id=check_id,
                plan_id=plan.id,
                plan_revision=plan.revision,
                checked_at=checked_at,
                status="ok" if counts["exceeded"] == 0 and counts["review"] == 0 else "partial",
                summary=snapshot["summary"],
                counts=counts,
                snapshot=snapshot,
            )
        )
        plan.status = "checked"
        db.flush()
        return check_id


def save_draft(payload: dict[str, Any]) -> str:
    draft_id = f"drf-{uuid4().hex[:10]}"
    with SessionLocal.begin() as db:
        db.add(AssistantDraft(id=draft_id, payload=payload))
    return draft_id


def get_draft(draft_id: str) -> dict[str, Any] | None:
    with SessionLocal() as db:
        item = db.get(AssistantDraft, draft_id)
        return {"id": item.id, "payload": item.payload} if item else None


def legacy_records(limit: int = 30) -> list[dict[str, Any]]:
    with SessionLocal() as db:
        rows = db.scalars(select(Record).order_by(Record.created_at.desc()).limit(limit)).all()
        return [
            {
                "id": row.id,
                "kind": row.kind,
                "status": row.status,
                "summary": str((row.result or {}).get("summary", "")),
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]


class ReviewConflict(ValueError):
    """复核备忘录的页面修订号已过期。"""

    def __init__(self, message: str, current: int | None = None) -> None:
        super().__init__(message)
        self.current = current


def save_review(source_check_id: str, result: dict[str, Any], review_id: str = "") -> str:
    review_id = review_id or uuid4().hex[:12]
    with SessionLocal() as db:
        if db.get(Record, review_id) is not None:
            return review_id
    fields = {"source_check_id": source_check_id, "revision": 1}
    with SessionLocal.begin() as db:
        db.add(Record(id=review_id, kind="rights-review", status="draft", fields=fields, result=result))
    return review_id


def get_review(review_id: str) -> dict[str, Any] | None:
    with SessionLocal() as db:
        row = db.get(Record, review_id)
        if row is None or row.kind != "rights-review":
            return None
        return {
            "id": row.id,
            "kind": row.kind,
            "status": row.status,
            "fields": row.fields,
            "result": row.result,
            "created_at": row.created_at.isoformat(),
        }


def update_review(review_id: str, body: str, expected_revision: int, edited_at: str) -> int:
    conn = sqlite3.connect(str(DB_PATH), timeout=8, isolation_level=None)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT fields, result FROM records WHERE id = ?", (review_id,)).fetchone()
        if row is None:
            conn.rollback()
            raise KeyError(review_id)
        fields = dict(json.loads(row["fields"]))
        result = dict(json.loads(row["result"]))
        current = int(fields.get("revision", 1))
        if current != int(expected_revision):
            conn.rollback()
            raise ReviewConflict(f"当前 revision={current}", current)
        result.setdefault("memo", {})["body"] = body[:6000]
        result["memo"]["edited_at"] = edited_at
        result["revision"] = current + 1
        fields["revision"] = current + 1
        conn.execute(
            "UPDATE records SET status='draft', fields=?, result=? WHERE id=?",
            (json.dumps(fields, ensure_ascii=False), json.dumps(result, ensure_ascii=False), review_id),
        )
        conn.commit()
        return current + 1
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def reset_database() -> None:
    """Test-only reset of business tables while preserving the legacy records table."""
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            if table.name != "records":
                connection.execute(table.delete())
    seed_database()


__all__ = [
    "Asset",
    "AssistantDraft",
    "Base",
    "DB_PATH",
    "PlanItem",
    "Record",
    "ReleaseCheck",
    "ReleasePlan",
    "RightsEvidence",
    "RightsTerm",
    "SessionLocal",
    "create_asset",
    "create_check",
    "dashboard_data",
    "get_asset",
    "get_check",
    "get_draft",
    "get_evidence",
    "init_db",
    "legacy_records",
    "list_assets",
    "list_checks",
    "reset_database",
    "save_draft",
    "save_plan",
    "seed_database",
    "update_term",
]
