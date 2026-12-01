# Rights Ledger

**A release-rights binder: keep assets, source documents, terms, expiry, channels, credit, and one release plan in the same place — then check every planned cell against the evidence.**

Rights Ledger does not give legal advice. It makes the gap visible: which asset, on which channel, under which signed term, with which source document, and what still needs a human decision before publishing.

![Rights Ledger workbench](assets/shots/02-workbench-1280.png)

## What it does

The workflow is deliberately narrow:

1. **Asset register** — name, kind, source/author, thumbnail.
2. **Rights terms** — term status, start/end, allowed channels, credit, territory, restrictions, ambiguity note, linked evidence.
3. **Evidence file** — title, document version, page, quotable sentence, full text, SHA-256, original download.
4. **Release plan** — release date and a `6 assets × 4 channels` matrix; tick only what this release will actually use.
5. **Check and archive** — immutable snapshot with `ok / exceeded / review / unplanned` per cell. A later edit marks the old check stale instead of overwriting it.
6. **Evidence pack** — CSV, Markdown, asset register, evidence index, and a ZIP containing the source texts plus a SHA-256 manifest.

`review` is never treated as usable. `unplanned` is not reported as an exception. Editing a plan or rights term uses `base_revision`; a stale browser submit gets a 409 conflict page instead of silently overwriting another edit.

## Real sample

Six fictional assets, five fictional source documents, one winter release plan, and 15 planned cells. The same snapshot drives the landing page, workbench, check page, and exports:

```text
15 planned: 10 ok, 2 exceeded, 3 need review, 9 unplanned.
```

- `AST-005` print ticket illustration: expired on `2026-11-15`, still planned for a `2026-12-20` print run.
- `AST-006` social icon set: cleared for web and social only, not print.
- `AST-004` tide ambience: no evidence on file, and the source does not say whether “brand-related communication” includes email EDM. Web, social, and email all stay in review.

## Run it

Requires Python 3.10+ and [uv](https://github.com/astral-sh/uv).

```bash
uv sync --locked
uv run python -m rights_ledger seed
uv run python -m rights_ledger web --port 8000
```

Open `http://127.0.0.1:8000`.

With Docker:

```bash
docker build -t rights-ledger:0.1.3 .
docker run --rm -p 8000:8000 -v rights-ledger-data:/app/data rights-ledger:0.1.3
```

The database defaults to `data/rights-ledger.db` and can be overridden with `RIGHTS_LEDGER_DB`. Existing databases that only have the old `records` table are migrated on startup; legacy rows are preserved.

## Pages

| Page | Path |
| --- | --- |
| Landing | `/` |
| Current release | `/app` |
| Asset register | `/app/assets` |
| Asset detail | `/app/assets/{id}` |
| New asset | `/app/assets/new` |
| Evidence | `/app/evidence/{id}` |
| Plan editor | `/app/plans/{id}` |
| Check history | `/app/checks` |
| Check result | `/app/checks/{id}` |
| AI assistant | `/app/assistant` |
| Settings | `/app/settings` |
| Model settings | `/app/settings/ai` |
| Help | `/help` |
| Health | `/health` |

## Exports and determinism

- `release-check.csv`: all 24 cells, planned flag, status, reason, placement, evidence, term fields.
- `release-check.md`: human-readable check for a reviewer, including 15 planned items and 9 unplanned cells.
- `asset-register.csv`: assets, source, term status, dates, channels, credit, territory, restrictions, evidence count.
- `evidence-index.csv`: evidence ID, version, page, quote, SHA-256, confirmation status.
- `evidence-pack.zip`: the four files above, `evidence/*.txt`, and `manifest.json`.

ZIP entries use a fixed timestamp `2026-11-30T00:00:00`; the manifest has no wall-clock field, so two exports of the same snapshot are byte-identical. `uv run python -m rights_ledger export` writes real files to `examples/` and records the repeat-export hashes in `determinism.json`.

## AI boundary

The assistant only proposes field candidates from supplied source text, with `field / page / quote` provenance. Every candidate is marked “pending confirmation” and never written directly to a formal record. Missing config, auth failure, rate limits, timeouts, or invalid JSON leave the source text intact for manual entry.

API keys are encrypted at rest with Fernet on the local machine; the page only shows the last four characters. Real model connectivity must be verified with the user's own key. CI does not call a third-party model.

## Engineering

FastAPI + Jinja2 + SQLite + SQLAlchemy 2.0 + Alembic + Pydantic + Typer, Python ≥3.10.

```text
rights_ledger/
  domain/      pure checks, matrix, CSV/Markdown/ZIP exports
  app/         use-case service and AI draft boundary
  ports/       model and store protocols
  adapters/    SQLite, Alembic, OpenAI-compatible client
  iface/       web routes, CLI, product config, settings
migrations/    0001 legacy records, 0002 seven workbench tables
evidence/      five fictional source documents
examples/      real exported sample files
assets/shots/  thirteen desktop/mobile screenshots plus demo.gif
```

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy rights_ledger
uv run pytest --cov=rights_ledger
uv run python -m rights_ledger export
```

Local `v0.1.3`: 33 tests pass; ruff/format/mypy over 19 source files; coverage 80%. The settings page now has a regression for 303-save, banner, and query-string-free refresh with values preserved. Four same-commit settings screenshots at 1280/390 have no horizontal overflow; the 390 view is an emulated viewport, not a physical phone.

## Known limits

- Local single-user app; no login or role-based permissions.
- Checks stop at recorded terms plus confirmed evidence; this is not a legal opinion.
- Multiple evidence files may exist for one asset, but the check uses the one linked to the rights term. Version conflicts need a human decision.
- Real model keys, Safari/older Android, weak network, mobile keyboard, print sizing, and real-user trials are not verified.
- All six assets, five evidence documents, and the sample brand are fictional.

## License

MIT.

---

Xiaomi · GitHub [@wushiyi105-jpg](https://github.com/wushiyi105-jpg) · 17612850106
