"""FastAPI + Jinja workbench for the rights archive."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from rights_ledger.adapters import db
from rights_ledger.adapters.model_api import OpenAICompatibleClient
from rights_ledger.app import review_task, service
from rights_ledger.app.ai_review import ReviewError, review_markdown
from rights_ledger.app.assistant import generate_draft
from rights_ledger.domain.checks import rows_by_asset
from rights_ledger.domain.errors import DomainError, NotFound, RevisionConflict
from rights_ledger.iface.config import PRODUCT
from rights_ledger.iface.settings_store import SettingsError, SettingsStore
from rights_ledger.ports.model_client import ModelClient, ModelError

ROOT = Path(__file__).resolve().parents[2]
SLUG = PRODUCT["slug"]
settings_store = SettingsStore(db.SETTINGS_PATH, default_unit="渠道")
TEMPLATES = Jinja2Templates(directory=str(ROOT / "templates"))
TEMPLATES.env.globals["config_fingerprint"] = lambda: review_task.config_fingerprint(settings_store.ai_config() or {})
TEMPLATES.env.globals["current_destination"] = lambda: review_task.destination_label(settings_store.ai_config() or {})
TEMPLATES.env.globals["current_model"] = lambda: (settings_store.ai_config() or {}).get("model", "")
TEMPLATES.env.globals["p"] = PRODUCT
try:
    _dist_version = __import__("importlib.metadata", fromlist=["version"]).version
    PRODUCT["version"] = _dist_version(PRODUCT.get("slug") or PRODUCT["name"].lower())
except Exception:
    pass
TEMPLATES.env.globals["channels"] = PRODUCT["channels"]
TEMPLATES.env.globals["asset_kinds"] = PRODUCT["asset_kinds"]
TEMPLATES.env.globals["thumb_choices"] = PRODUCT["thumb_choices"]

app = FastAPI(title=PRODUCT["name"])
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
db.init_db()


def _render(request: Request, name: str, context: dict[str, Any] | None = None, status_code: int = 200):
    payload = {"p": PRODUCT, "active": "", "error": "", "notice": ""}
    payload.update(context or {})
    return TEMPLATES.TemplateResponse(request, name, payload, status_code=status_code)


def _attachment_headers(filename: str) -> dict[str, str]:
    """RFC 6266/5987 header that survives a Chinese evidence filename."""
    fallback = filename.encode("ascii", "ignore").decode("ascii").replace('"', "_").strip() or "download.txt"
    return {"Content-Disposition": f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"}


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: HTTPException):
    return _render(request, "not_found.html", {"message": str(exc.detail)}, status_code=404)


@app.get("/health", response_class=JSONResponse)
def health():
    ctx = service.dashboard()
    return {
        "status": "ok",
        "version": PRODUCT["version"],
        "assets": len(ctx.get("assets", [])),
        "planned": ctx.get("counts", {}).get("planned", 0),
        "checks": len(service.checks()),
    }


@app.get("/", response_class=HTMLResponse)
def landing(request: Request):
    ctx = service.dashboard("plan-mist-2026")
    return _render(request, "landing.html", ctx)


@app.get("/app", response_class=HTMLResponse)
def workbench(request: Request):
    ctx = service.dashboard()
    ctx["active"] = "workbench"
    return _render(request, "dashboard.html", ctx)


@app.get("/app/assets", response_class=HTMLResponse)
def assets_page(request: Request):
    return _render(request, "assets.html", {"assets": service.asset_list(), "active": "assets"})


def _default_asset_values() -> dict[str, Any]:
    return {
        "name": "",
        "kind": "图片",
        "source_note": "",
        "thumb": "assets/cover-blank.svg",
        "evidence_title": "",
        "document_version": "",
        "page": "",
        "quote": "",
        "full_text": "",
        "expiry": "",
        "channels": "web",
        "selected_channels": ["web"],
        "credit": "",
        "territory": "中国大陆",
        "restrictions": "",
        "ambiguity_note": "",
        "term_status": "needs_review",
        "evidence_status": "needs_review",
    }


def _asset_form_context(
    values: dict[str, Any] | None = None, error: str = "", draft: dict[str, Any] | None = None
) -> dict[str, Any]:
    return {"values": values or _default_asset_values(), "error": error, "draft": draft, "active": "assets"}


@app.get("/app/assets/new", response_class=HTMLResponse)
def asset_new_page(request: Request, draft: str = ""):
    values = None
    draft_payload = None
    if draft:
        rec = db.get_draft(draft)
        if rec is None:
            raise HTTPException(404, "AI 草稿不存在")
        draft_payload = rec
        values = service.draft_values(rec["payload"])
    return _render(request, "asset_form.html", _asset_form_context(values, draft=draft_payload))


def _asset_payload_from_form(form) -> tuple[dict[str, Any], dict[str, Any]]:
    channels = [str(item) for item in (form.getlist("channels") or [])]
    if not channels:
        raw = str(form.get("channels_text") or "")
        channels = [part.strip() for part in raw.replace("，", ",").split(",") if part.strip()]
    payload = {
        "name": str(form.get("name") or ""),
        "kind": str(form.get("kind") or "图片"),
        "source_note": str(form.get("source_note") or ""),
        "thumb": str(form.get("thumb") or "assets/cover-blank.svg"),
        "evidence_title": str(form.get("evidence_title") or ""),
        "document_version": str(form.get("document_version") or ""),
        "page": str(form.get("page") or ""),
        "quote": str(form.get("quote") or ""),
        "full_text": str(form.get("full_text") or ""),
        "expiry": str(form.get("expiry") or ""),
        "allowed_channels": channels,
        "channels": ",".join(channels),
        "selected_channels": channels,
        "credit": str(form.get("credit") or ""),
        "territory": str(form.get("territory") or ""),
        "restrictions": str(form.get("restrictions") or ""),
        "ambiguity_note": str(form.get("ambiguity_note") or ""),
        "term_status": "confirmed" if form.get("term_confirmed") else "needs_review",
        "evidence_status": "confirmed" if form.get("evidence_confirmed") else "needs_review",
    }
    return payload, {**payload, "selected_channels": channels, "channels": ",".join(channels)}


@app.post("/app/assets/new", response_class=HTMLResponse)
async def asset_new_submit(request: Request):
    form = await request.form()
    payload, values = _asset_payload_from_form(form)
    if not payload["allowed_channels"]:
        return _render(request, "asset_form.html", _asset_form_context(values, "至少选择一个授权渠道"), status_code=400)
    try:
        asset_id = db.create_asset(payload)
    except DomainError as exc:
        return _render(request, "asset_form.html", _asset_form_context(values, str(exc)), status_code=400)
    return RedirectResponse(f"/app/assets/{asset_id}?saved=1", status_code=303)


@app.get("/app/assets/{asset_id}", response_class=HTMLResponse)
def asset_page(request: Request, asset_id: str, saved: int = 0):
    try:
        asset = service.asset_detail(asset_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    return _render(request, "asset.html", {"asset": asset, "active": "assets", "saved": bool(saved)})


def _int_or_zero(value: Any) -> int:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return 0


@app.post("/app/assets/{asset_id}/rights", response_class=HTMLResponse)
async def asset_rights_save(request: Request, asset_id: str):
    form = await request.form()
    channels = [str(item) for item in form.getlist("channels")]
    base_revision = _int_or_zero(form.get("base_revision"))
    try:
        db.update_term(
            asset_id,
            base_revision,
            name=str(form.get("name") or ""),
            kind=str(form.get("kind") or "图片"),
            source_note=str(form.get("source_note") or ""),
            expiry=str(form.get("expiry") or ""),
            allowed_channels=channels,
            credit=str(form.get("credit") or ""),
            territory=str(form.get("territory") or ""),
            restrictions=str(form.get("restrictions") or ""),
            ambiguity_note=str(form.get("ambiguity_note") or ""),
            status=str(form.get("status") or "needs_review"),
            evidence_id=str(form.get("evidence_id") or ""),
        )
    except RevisionConflict as exc:
        return _render(
            request,
            "conflict.html",
            {
                "title": "这条素材已被更新",
                "message": str(exc),
                "current_revision": exc.current_revision,
                "back_url": f"/app/assets/{asset_id}",
                "active": "assets",
            },
            status_code=409,
        )
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except DomainError as exc:
        asset = service.asset_detail(asset_id)
        return _render(request, "asset.html", {"asset": asset, "active": "assets", "error": str(exc)}, status_code=400)
    return RedirectResponse(f"/app/assets/{asset_id}?saved=1", status_code=303)


@app.get("/app/evidence/{evidence_id}", response_class=HTMLResponse)
def evidence_page(request: Request, evidence_id: str):
    try:
        evidence = service.evidence_detail(evidence_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    return _render(request, "evidence.html", {"evidence": evidence, "active": "assets"})


@app.get("/app/evidence/{evidence_id}/download")
def evidence_download(evidence_id: str):
    try:
        evidence = service.evidence_detail(evidence_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    filename = evidence.get("original_filename") or f"{evidence_id}.txt"
    return Response(
        evidence.get("full_text") or evidence.get("quote") or "",
        media_type="text/plain; charset=utf-8",
        headers=_attachment_headers(filename),
    )


@app.get("/app/plans/{plan_id}", response_class=HTMLResponse)
def plan_page(request: Request, plan_id: str):
    ctx = service.dashboard(plan_id)
    if not ctx.get("plan"):
        raise HTTPException(404, "发布计划不存在")
    ctx["selected"] = {f"{item['asset_id']}|{item['channel']}" for item in ctx["items"]}
    ctx["active"] = "workbench"
    return _render(request, "plan_edit.html", ctx)


@app.post("/app/plans/{plan_id}", response_class=HTMLResponse)
async def plan_save(request: Request, plan_id: str):
    form = await request.form()
    selected = [str(item) for item in form.getlist("cell")]
    cells: list[tuple[str, str]] = []
    for value in selected:
        if "|" in value:
            asset_id, channel = value.split("|", 1)
            cells.append((asset_id, channel))
    try:
        db.save_plan(
            plan_id,
            _int_or_zero(form.get("base_revision")),
            str(form.get("name") or ""),
            str(form.get("release_date") or ""),
            str(form.get("owner") or ""),
            str(form.get("notes") or ""),
            cells,
        )
    except RevisionConflict as exc:
        return _render(
            request,
            "conflict.html",
            {
                "title": "计划已更新",
                "message": str(exc),
                "current_revision": exc.current_revision,
                "back_url": f"/app/plans/{plan_id}",
                "active": "workbench",
            },
            status_code=409,
        )
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except DomainError as exc:
        ctx = service.dashboard(plan_id)
        ctx["selected"] = {f"{a}|{c}" for a, c in cells}
        ctx["error"] = str(exc)
        ctx["active"] = "workbench"
        return _render(request, "plan_edit.html", ctx, status_code=400)
    if form.get("then_check"):
        check_id = db.create_check(plan_id)
        return RedirectResponse(f"/app/checks/{check_id}", status_code=303)
    return RedirectResponse("/app?saved_plan=1", status_code=303)


@app.post("/app/plans/{plan_id}/check")
def plan_check(plan_id: str):
    try:
        check_id = service.make_check(plan_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    return RedirectResponse(f"/app/checks/{check_id}", status_code=303)


@app.get("/app/checks", response_class=HTMLResponse)
def checks_page(request: Request):
    return _render(request, "checks.html", {"checks": service.checks(), "active": "checks"})


def _check_context(check_id: str) -> dict[str, Any]:
    try:
        check = service.check_detail(check_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    snapshot = check["snapshot"]
    current = service.dashboard(snapshot["plan"]["id"])
    return {
        "check": check,
        "snapshot": snapshot,
        "rows": rows_by_asset(snapshot["assets"], snapshot["cells"]),
        "exceptions": [cell for cell in snapshot["cells"] if cell.get("planned") and cell.get("status") != "ok"],
        "evidence_count": sum(len(asset.get("evidence") or []) for asset in snapshot["assets"]),
        "stale": bool(current.get("plan") and current["plan"]["revision"] != snapshot["plan"]["revision"]),
        "current_plan": current.get("plan"),
        "active": "checks",
    }


def _download(check_id: str, name: str, content: bytes, media_type: str, filename: str):
    return Response(content, media_type=media_type, headers=_attachment_headers(filename))


@app.get("/app/checks/{check_id}.csv")
def check_csv_download(check_id: str):
    _, files = service.export_files(check_id)
    return _download(
        check_id, "csv", files["release-check.csv"], "text/csv; charset=utf-8", f"{check_id}-release-check.csv"
    )


@app.get("/app/checks/{check_id}.md")
def check_md_download(check_id: str):
    _, files = service.export_files(check_id)
    return _download(
        check_id, "md", files["release-check.md"], "text/markdown; charset=utf-8", f"{check_id}-release-check.md"
    )


@app.get("/app/checks/{check_id}/evidence.csv")
def check_evidence_download(check_id: str):
    _, files = service.export_files(check_id)
    return _download(
        check_id, "evidence", files["evidence-index.csv"], "text/csv; charset=utf-8", f"{check_id}-evidence-index.csv"
    )


@app.get("/app/checks/{check_id}/assets.csv")
def check_assets_download(check_id: str):
    _, files = service.export_files(check_id)
    return _download(
        check_id, "assets", files["asset-register.csv"], "text/csv; charset=utf-8", f"{check_id}-asset-register.csv"
    )


@app.get("/app/checks/{check_id}.zip")
def check_zip_download(check_id: str):
    _, files = service.export_files(check_id)
    return _download(
        check_id, "zip", files["evidence-pack.zip"], "application/zip", f"rights-ledger-{check_id}-evidence.zip"
    )


@app.get("/app/checks/{check_id}", response_class=HTMLResponse)
def check_page(request: Request, check_id: str):
    return _render(request, "check_result.html", _check_context(check_id))


def _check_record(check_id: str) -> dict[str, Any] | None:
    try:
        return service.check_detail(check_id)
    except NotFound:
        return None


def _review_view(
    request: Request,
    check: dict[str, Any] | None,
    review: dict[str, Any] | None,
    error: str = "",
    saved: bool = False,
    status_code: int = 200,
) -> HTMLResponse:
    return TEMPLATES.TemplateResponse(
        request,
        "ai_review.html",
        {
            "check": check,
            "review": review,
            "ai": settings_store.ai_view(),
            "error": error,
            "saved": saved,
            "active": "checks",
        },
        status_code=status_code,
    )


@app.get("/app/checks/{check_id}/review", response_class=HTMLResponse)
def review_page(request: Request, check_id: str):
    check = _check_record(check_id)
    if check is None:
        return PlainTextResponse("核验单不存在", status_code=404)
    return _review_view(request, check, None)


@app.post("/app/checks/{check_id}/review")
def review_run(request: Request, check_id: str, confirm_send: str = Form(""), config_fingerprint: str = Form("")):
    check = _check_record(check_id)
    if check is None:
        return PlainTextResponse("核验单不存在", status_code=404)
    if confirm_send != "1":
        return _review_view(request, check, None, error="请先勾选确认发送范围，再让模型复核。", status_code=400)
    config = settings_store.ai_config()
    if config is None or config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开确认页后再发送。", status_code=409)
    if config is None:
        return _review_view(
            request,
            check,
            None,
            error="尚未保存完整的 Base URL、模型名和 Key；请先到模型设置，或继续手工核验。",
        )
    try:
        token = str(check.get("updated_at") or check_id)
        state = review_task.new_task(check, config, f"review:{check_id}:{token}", token)
        state, _created = review_task.create_task(state)
        if state["status"] != "done":
            state = _drive_task(state, check, config)
        if state["status"] != "done":
            return RedirectResponse(f"/app/review-tasks/{state['task_id']}", status_code=303)
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    except (ModelError, ReviewError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        return _review_view(request, check, None, error=message, status_code=400)


def _drive_task(state: dict[str, Any], rec: dict[str, Any], config: dict[str, str]) -> dict[str, Any]:
    def save(st: dict[str, Any], expected: int) -> None:
        review_task.save_task(st, expected)

    state = review_task.drive(state, rec, build_model_client(config), config, save)
    if state["status"] == "done" and not state.get("review_id"):
        _save_completed_review(state)
        return state
    expected = int(state["version"])
    state["version"] = expected + 1
    review_task.save_task(state, expected)
    return state


def _save_completed_review(state: dict[str, Any]) -> str:
    if state.get("review_id"):
        return str(state["review_id"])
    review = dict(state.get("result") or {})
    review_id = db.save_review(str(state["run_id"]), review, f"review-{state['task_id']}")
    expected = int(state["version"])
    state["version"] = expected + 1
    state["review_id"] = review_id
    review_task.save_task(state, expected)
    return review_id


@app.get("/app/review-tasks/{task_id}", response_class=HTMLResponse)
def review_task_page(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return PlainTextResponse("复核任务不存在", status_code=404)
    return TEMPLATES.TemplateResponse(request, "review_task.html", {"task": state})


@app.post("/app/review-tasks/{task_id}/advance")
def review_task_advance(task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app/records", status_code=303)
    rec = _check_record(str(state["run_id"]))
    config = settings_store.ai_config()
    if rec is None or config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] == "done":
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    if state["status"] in ("paused", "failed"):
        try:
            review_task.resume_task(state)
        except review_task.TaskConflict:
            pass
        state = review_task.get_task(task_id) or state
    try:
        state = _drive_task(state, rec, config)
    except review_task.TaskConflict:
        state = review_task.get_task(task_id) or state
    if state["status"] == "done":
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/cancel")
def review_task_cancel(task_id: str):
    state = review_task.get_task(task_id)
    if state is not None and state["status"] in ("running", "paused", "failed"):
        try:
            review_task.cancel_task(state, int(state["version"]))
        except review_task.TaskConflict:
            pass
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/reconfirm")
def review_task_reconfirm(task_id: str, config_fingerprint: str = Form("")):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app/records", status_code=303)
    config = settings_store.ai_config()
    if config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] != "config_changed":
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开任务页后再确认。", status_code=409)
    expected = int(state["version"])
    state["version"] = expected + 1
    state["status"] = "running"
    state["config_fingerprint"] = review_task.config_fingerprint(config)
    state["destination"] = review_task.destination_label(config)
    state["model_label"] = config["model"]
    state["deadline_at"] = (datetime.now(timezone.utc) + review_task.TASK_TTL).isoformat()
    state["last_error"] = ""
    review_task.save_task(state, expected)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/resume")
def review_task_resume(task_id: str):
    state = review_task.get_task(task_id)
    if state is not None:
        try:
            review_task.resume_task(state)
        except review_task.TaskConflict:
            pass
    return review_task_advance(task_id)


@app.get("/app/reviews/{review_id}.md", response_class=PlainTextResponse)
def review_export_md(review_id: str):
    review = db.get_review(review_id)
    if review is None:
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    return PlainTextResponse(
        review_markdown(review),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{review_id}.md"'},
    )


@app.get("/app/reviews/{review_id}", response_class=HTMLResponse)
def review_detail(request: Request, review_id: str, saved: int = 0):
    review = db.get_review(review_id)
    if review is None:
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    check = _check_record(str(review["result"].get("source_check_id", "")))
    if check is None:
        return PlainTextResponse("原核验单不存在", status_code=404)
    return _review_view(request, check, review, saved=bool(saved))


@app.post("/app/reviews/{review_id}/memo")
def review_save_memo(
    request: Request,
    review_id: str,
    memo_body: str = Form(""),
    expected_revision: int = Form(...),
):
    review = db.get_review(review_id)
    if review is None:
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    body = memo_body.strip()
    if not body:
        return PlainTextResponse("权利处置备忘录不能为空", status_code=400)
    result = review["result"]
    result["memo"]["body"] = body[:6000]
    result["memo"]["edited_at"] = datetime.now(timezone.utc).isoformat()
    try:
        db.update_review(review_id, body, expected_revision, result["memo"]["edited_at"])
    except db.ReviewConflict as exc:
        current = db.get_review(review_id)
        if current is None:
            return PlainTextResponse("AI 复核记录不存在", status_code=404)
        check = _check_record(str(current["result"].get("source_check_id", "")))
        if check is None:
            return PlainTextResponse("原核验单不存在", status_code=404)
        current["result"]["memo"]["body"] = body[:6000]
        return _review_view(
            request,
            check,
            current,
            error=f"{exc}；你刚才的编辑已保留，可直接再次保存。",
            status_code=409,
        )
    return RedirectResponse(f"/app/reviews/{review_id}?saved=1", status_code=303)


def build_model_client(config: dict[str, str]) -> ModelClient:
    return OpenAICompatibleClient(
        config["base_url"], config["model"], config["api_key"], ROOT / "prompts" / "rights-ledger_extract.md"
    )


@app.get("/app/assistant", response_class=HTMLResponse)
def assistant_page(request: Request):
    return _render(
        request,
        "assistant.html",
        {
            "ai": settings_store.ai_view(),
            "text": PRODUCT["sample_text"],
            "proposal": None,
            "draft_id": "",
            "active": "assistant",
        },
    )


@app.post("/app/assistant", response_class=HTMLResponse)
def assistant_run(request: Request, text: str = Form("")):
    config = settings_store.ai_config()
    if config is None:
        return _render(
            request,
            "assistant.html",
            {
                "ai": settings_store.ai_view(),
                "text": text,
                "proposal": None,
                "draft_id": "",
                "error": "还没有保存完整的模型配置。可以先手工新建素材，或去设置页接入自己的模型。",
                "active": "assistant",
            },
        )
    try:
        draft = generate_draft(text, build_model_client(config), PRODUCT["ai_fields"], config["model"])
    except ModelError as exc:
        return _render(
            request,
            "assistant.html",
            {
                "ai": settings_store.ai_view(),
                "text": text,
                "proposal": None,
                "draft_id": "",
                "error": exc.message,
                "active": "assistant",
            },
        )
    except (ValueError, TypeError) as exc:
        return _render(
            request,
            "assistant.html",
            {
                "ai": settings_store.ai_view(),
                "text": text,
                "proposal": None,
                "draft_id": "",
                "error": f"模型返回的字段无法校验：{exc}",
                "active": "assistant",
            },
        )
    draft["draft_id"] = db.save_draft(draft)
    return _render(
        request,
        "assistant.html",
        {
            "ai": settings_store.ai_view(),
            "text": text,
            "proposal": draft,
            "draft_id": draft["draft_id"],
            "active": "assistant",
        },
    )


@app.get("/app/assistant/apply/{draft_id}")
def assistant_apply(draft_id: str):
    if db.get_draft(draft_id) is None:
        raise HTTPException(404, "AI 草稿不存在")
    return RedirectResponse(f"/app/assets/new?draft={draft_id}", status_code=303)


@app.get("/app/me", response_class=HTMLResponse)
def me_page(request: Request):
    return _render(request, "me.html", {"settings": settings_store.read(), "active": "me"})


@app.get("/app/settings", response_class=HTMLResponse)
def settings_page(request: Request, saved: int = 0):
    return _render(
        request,
        "settings.html",
        {"settings": settings_store.read(), "ai": settings_store.ai_view(), "saved": bool(saved), "active": "settings"},
    )


@app.post("/app/settings")
def settings_save(display_name: str = Form("本机用户"), unit: str = Form("渠道")):
    settings_store.save_profile(display_name, unit)
    return RedirectResponse("/app/settings?saved=1", status_code=303)


@app.get("/app/settings/ai", response_class=HTMLResponse)
def ai_settings_page(request: Request, saved: int = 0):
    return _render(
        request, "settings_ai.html", {"ai": settings_store.ai_view(), "saved": bool(saved), "active": "settings"}
    )


@app.post("/app/settings/ai", response_class=HTMLResponse)
def ai_settings_save(request: Request, base_url: str = Form(""), model: str = Form(""), api_key: str = Form("")):
    settings_store.save_ai(base_url, model, api_key)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/test", response_class=HTMLResponse)
def ai_settings_test(request: Request):
    config = settings_store.ai_config()
    if config is None:
        return _render(
            request,
            "settings_ai.html",
            {
                "ai": settings_store.ai_view(),
                "error": "先保存 Base URL、模型名和 Key，再测试",
                "saved": False,
                "active": "settings",
            },
        )
    try:
        build_model_client(config).test_connection()
    except (ModelError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        settings_store.mark_test(False, message)
        return _render(
            request,
            "settings_ai.html",
            {
                "ai": settings_store.ai_view(),
                "error": message,
                "saved": False,
                "active": "settings",
            },
        )
    settings_store.mark_test(True)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/delete-key")
def ai_settings_delete():
    settings_store.delete_key()
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/clear")
def ai_settings_clear():
    settings_store.delete_key()
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.get("/app/legacy", response_class=HTMLResponse)
def legacy_page(request: Request):
    return _render(request, "legacy.html", {"records": db.legacy_records(), "active": "legacy"})


@app.get("/app/records")
def legacy_redirect():
    return RedirectResponse("/app/legacy", status_code=307)


@app.get("/help", response_class=HTMLResponse)
def help_page(request: Request):
    return _render(request, "help.html", {"active": "help"})
