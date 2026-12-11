# Contributing

Cutline accepts two kinds of contribution: data records and code. Review them separately.

## Before you start

```bash
uv sync --all-extras --frozen
pnpm --dir studio install --frozen-lockfile
pnpm --dir studio build
uv run pytest -m "not browser"
```

Add a passing test and, for a real fix, one intentionally failing test that demonstrates the defect it repairs. Keep the change narrow.

## A new section lesson

A section contribution is a JSON record in `catalog/sections/` (or staged with `cutline catalog add --file`). Include:

- The canonical source link and the date you actually inspected it.
- The section role and the visitor question.
- What you observed, why it helps, and a case where it fails.
- The evidence category (`observed_dom`, `observed_event`, `sampled_frames`, `inferred`, `authored` or `unknown`).
- Per-field media permissions and attribution.
- A text alternative for every visual.

Do not invent an observation from a brand's reputation. Do not copy a gallery's review, arrangement or images. A link does not grant rights to its media. If you did not open the page, say so.

```bash
uv run cutline catalog add --file my-record.json
uv run cutline catalog validate --strict
```

The record stays `pending` in staging until a curator reviews it.

## A motion recipe

Include the starting and ending state, trigger, tracks, interruption, mobile behavior, static fallback and a reproducible demo. Timings are authored proposals; a screenshot cannot establish an easing curve. Never infer an exact library or shader from pixels.

## Code

- Python: Ruff line length 100 (long authored HTML strings are exempt), type-friendly Pydantic v2 boundaries. Run `uv run ruff check src scripts tests`.
- TypeScript: strict mode. Run `pnpm --dir studio run typecheck` and `pnpm --dir studio test`.
- Public contracts: change the Pydantic model, regenerate with `uv run python scripts/generate_schemas.py`, and commit the generated JSON Schema and TypeScript views. Add a change-log entry.
- Never add a dependency for a capability the standard library already provides.
- Do not add network access to the core path.

## Removal and corrections

If you own material that should be corrected or removed, open a removal request with the record ID, the affected media, and the requested action. Use this template:

```text
Record ID:
URL or media:
Relationship to the material:
Requested action (correct / remove metadata / remove media / remove record):
Evidence:
Date:
```

A maintainer will verify the record, generate a removal manifest, invalidate dependent thumbnails and reindex. Nothing is sent to the source automatically.

## Review checklist

- [ ] The change is scoped to the issue.
- [ ] No customer, price, benchmark or measurement was invented.
- [ ] Illustrative examples are labeled in the UI.
- [ ] Reduced motion, keyboard, touch and no-JS behavior were checked where applicable.
- [ ] Tests pass and the generated contracts have no drift.
- [ ] No secret or machine path is in an artifact.
