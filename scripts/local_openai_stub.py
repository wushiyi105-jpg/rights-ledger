"""Local OpenAI-compatible test double for Rights Ledger v0.1.4 evidence only.

It is NOT a language model. It exercises the real HTTP adapter, tool planning,
judgment, explanation, memo save and revision-conflict paths without a key.
"""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _review_response(system: str, payload: dict) -> dict | None:
    if "Rights Ledger 权利复核规划器" in system:
        history = payload.get("history") or []
        context = payload.get("context") or {}
        last = history[-1] if history else {}
        counts = context.get("counts") or {}
        if last.get("tool") == "plan_context":
            action = "exceptions" if counts.get("problems", 0) else "finish"
        elif last.get("tool") == "exceptions":
            first = (context.get("exceptions") or [None])[0]
            action = "cell_context" if first else "review_basis"
        elif last.get("tool") == "cell_context":
            action = "review_basis"
        else:
            action = "finish"
        args: dict[str, object] = {}
        if action == "cell_context":
            first = (context.get("exceptions") or [None])[0]
            if first:
                args = {"cell_key": f"{first['asset_id']}|{first['channel']}"}
        return {"action": action, "args": args, "reason": f"根据 {last.get('tool')} 的真实返回继续"}

    if "Rights Ledger 权利复核判断" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        exceptions = context.get("exceptions") or []
        first = exceptions[0] if exceptions else {}
        severity = "high" if counts.get("problems", 0) else "none"
        source = f"cell:{first.get('asset_id', '')}.{first.get('channel', '')}.reason" if first else "metric:超出"
        return {
            "severity": severity,
            "categories": ["超出授权渠道" if severity == "high" else "计划内符合"],
            "rationale": (
                f"计划内 {counts.get('planned', 0)} 项用项，{counts.get('ok', 0)} 项符合，"
                f"{counts.get('exceeded', 0)} 项超出，{counts.get('review', 0)} 项待核实；"
                + (
                    "存在超出或待核实格，未处理前不要按本次计划对外发布。"
                    if counts.get("problems", 0)
                    else "计划内逐格均符合已录条件。"
                )
            ),
            "citations": [
                {"source": "metric:超出", "label": "超出"},
                {"source": source, "label": "异常格原因"},
                {"source": "tool:2", "label": "异常清单工具"},
            ],
            "uncertainties": ["授权期限与渠道需人工复核证据原件"],
        }

    if "Rights Ledger 权利复核解释" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        first = (context.get("exceptions") or [{}])[0]
        source = (
            f"cell:{first.get('asset_id', '')}.{first.get('channel', '')}.asset_name"
            if first.get("asset_id")
            else "metric:符合"
        )
        return {
            "summary": "逐格结论由领域层按本次快照计算；异常格先补授权或改渠道，再进入发布复核。",
            "points": [
                f"计划内 {counts.get('planned', 0)} 项，符合 {counts.get('ok', 0)}，"
                f"超出 {counts.get('exceeded', 0)}，待核实 {counts.get('review', 0)}。",
                "超出项换素材、改渠道或补授权；待核实项补证据或澄清条款。",
            ],
            "citations": [{"source": source, "label": "异常素材"}],
            "uncertainty": "",
        }

    if "Rights Ledger 权利处置备忘录生成" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        return {
            "title": "权利处置备忘录（草稿）",
            "body": (
                f"一、当前权利状态：计划内 {counts.get('planned', 0)} 项用项，"
                f"符合 {counts.get('ok', 0)}，超出 {counts.get('exceeded', 0)}，待核实 {counts.get('review', 0)}。\n"
                "二、提交前必须先处理：超出项换素材、改渠道或补授权；待核实项补证据或澄清条款。\n"
                "三、交接给复核人：核对证据原件、期限、渠道与署名后再发布，不要用旧核验单覆盖新计划。\n"
                "四、边界：只核对本次快照内已登记的素材、证据、期限、渠道与署名条件。"
            ),
            "citations": [{"source": "metric:符合", "label": "符合"}],
        }
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "RightsLedgerLocalStub/0.0"
    log_path: Path | None = None

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
            messages = payload.get("messages") or []
            system = next((m.get("content", "") for m in messages if m.get("role") == "system"), "")
            user = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        except (json.JSONDecodeError, AttributeError):
            self.send_error(400, "bad json")
            return
        if "只回复 ok" in user:
            content = "ok"
        else:
            try:
                review = _review_response(system, json.loads(user))
            except (json.JSONDecodeError, AttributeError):
                review = None
            content = json.dumps(
                review if review is not None else {"fields": {}, "missing": [], "notes": []},
                ensure_ascii=False,
            )
        body = json.dumps({"choices": [{"message": {"content": content}}]}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if self.log_path:
            with self.log_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"user": user, "returned": json.loads(content)}, ensure_ascii=False) + "\n")

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument("--log", default="")
    args = parser.parse_args()
    Handler.log_path = Path(args.log) if args.log else None
    if Handler.log_path:
        Handler.log_path.parent.mkdir(parents=True, exist_ok=True)
        Handler.log_path.write_text("", encoding="utf-8")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
