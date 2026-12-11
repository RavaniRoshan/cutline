# CLI reference

```
cutline [--json] [--debug] [--root ROOT] COMMAND ...
```

`--json` emits parseable JSON on stdout. Progress and diagnostics go to stderr. Exit codes: `0` success, `2` invalid invocation or input, `3` unavailable required dependency, `4` failed review gate, `5` internal error.

## Core commands

```bash
cutline init --root .
cutline doctor
cutline search "developer tool that stops spending" --section hero --offline --limit 4
cutline compose --brief examples/backstop/brief.json --pair signal,plate
cutline select --project backstop-example --revision 1 --candidate c-signal-boundary-trace
cutline draft --project backstop-example --revision 2
cutline export --project backstop-example --revision 2 --profile share
cutline demo --fixture backstop --offline
cutline serve --stdio
```

`select` accepts `--timing authored|brisk|considered` and `--motion auto|static|reduced`. A layout, palette or type swap alone is rejected with a compatible fallback.

`export` options:

- `--profile share|private` (share excludes brief, plans, selection-options and unlicensed media).
- `--formats html,md,json,css,zip`.
- `--out-dir DIR` copies the export into an authorized directory.
- `--merge-design` explicitly merges an existing DESIGN.md after writing a candidate and diff.
- `--strict` exits 4 if a file conflict is left unresolved.

## Catalogue

```bash
cutline catalog validate [--strict]
cutline catalog build [--output PATH]
cutline catalog add --file my-record.json
cutline catalog remove --id <record-id> --dry-run
cutline catalog remove --id <record-id> --yes
```

`validate` reports actual counts, open public-collection gates and warnings. `build` writes a disposable FTS index and manifest. `add` stages a record as `pending`. `remove` writes a local tombstone only after the dry run.

## Evidence and evaluation

```bash
cutline import evidence --manifest frames/manifest.json --project my-project
cutline import selection --file selection.json
cutline cleanup --project my-project --dry-run
cutline eval prepare --offline [--out artifacts/eval]
```

Evidence import accepts timestamped PNG/JPEG frames only in this build. Video decoding is not enabled; see `docs/BUILD_STATUS.md`.

## Review

```bash
cutline review --project my-project --revision 2 --target demo
```

The target must be `demo`/local or an administrator-configured exact origin. The command starts a bounded local browser job and prints its grouped findings. Exit 4 means a blocking finding or a blocked job.

## Demo fixtures

`--fixture` accepts `backstop`, `s01-request-budget`, `s02-storage-capacity`, `s03-code-review`, `s04-plan-options`, `s05-plaintext-edit`, `s06-data-cleanup`, `s07-build-pipeline`, `s08-onboarding`, `s09-studio-work`, `s10-local-workshop`, `s11-learning-feedback` or `s12-research-article`.

Output defaults to `artifacts/demo-<fixture>/` and includes the two-study studio, the full-page preview, the reference catalogue, DESIGN/MOTION/PAGE, tokens, timeline, brief and a manifest.

## Client registration

```bash
codex mcp add cutline -- cutline serve --stdio
claude mcp add --transport stdio cutline -- cutline serve --stdio
```

Use absolute executable and project paths for source installs, and quote paths containing spaces.
