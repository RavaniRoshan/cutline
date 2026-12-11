# Contracts

These files are generated from the Pydantic models in `src/cutline/domain/models.py` by `scripts/generate_schemas.py`.

- `*.schema.json` - JSON Schema 2020-12 structural contracts.
- `ts/*.ts` and `contracts.ts` - TypeScript structural views.
- `examples/*.json` - Valid example payloads used by tests.

JSON Schema describes shape and enums. Semantic rules (safe URLs, path containment, cross-field invariants such as "illustrative stories need disclosure") live in the Pydantic models and must be enforced by any consumer, not inferred from the schema alone.

Run `python scripts/generate_schemas.py --check` in CI to detect drift.
