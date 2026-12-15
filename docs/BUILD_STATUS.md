# Cutline build status

Checkpoint for resuming after a context compaction or a new session. Last updated 2026-12-11 (final local release candidate).

## Baseline

- The repository started with `plan.md` and the earlier prototype in `Cutline-MCP/cutline/` (`server.py`, `Cutline.html`, `render.py`, `test_mcp.py`, Backstop frames, nine curated links, the old SKILL.md).
- There was no root git repository, package metadata, lockfile or test runner.
- Legacy baseline, run in the supplied prototype directory with the new Python 3.12 environment: `.venv/bin/python test_mcp.py` → **PASS**, four tools through a real stdio client. `render.py` was not run because it rewrites the supplied PNG frames; the prototype was left intact.
- The prototype is retained unchanged as a versioned fixture. `plan.md` is authoritative.

## Environment

- Python 3.12.3, uv 0.12.22, Node 24, pnpm 10.15, Chromium from the local Playwright cache.
- `mcp==1.29.0` is pinned deliberately: the 2.x SDK renamed FastMCP to MCPServer. The adapter and protocol tests target the pinned SDK.
- Data directory: platform default, overridable with `CUTLINE_DATA_DIR`.
- No paid API, gallery account or network call is required for the local workflow.

## Milestones

| Milestone | Status | Evidence |
|---|---|---|
| M0 Baseline and toolchain | **PASS** | `pyproject.toml`, `uv.lock`, `studio/pnpm-lock.yaml`, schema generation + drift test, CI workflow, ADRs, canonical fixtures, legacy baseline. |
| M1 First complete local example | **PASS** | `cutline demo --fixture backstop --offline` produces `studies.html`, `preview.html`, DESIGN/MOTION/PAGE, tokens, timeline, brief and manifest. Offline `file://` checks at 320–1440 px. |
| M2 Catalog and discovery | **PARTIAL** | 12 original studies, 12 original lessons, 7 offline section roles, 6 directions, 11 recipes, FTS5 + in-memory fallback, removal tombstones, provider adapter with mocked failure tests. The official One Page Love endpoint was reached on 2026-12-12: both tools were listed and a live search returned 3 link-only references inside the 8-second budget (no media retained). The reproducible live test is network-marked and skipped by default. Public live collection remains **OPEN** (0/30 live domains, 0/60 live lessons, 0/8 live section roles, 0/12 live motion observations). |
| M3 Directions and story engine | **PASS** | Six direction families, five purposes, at least two treatments per purpose, 12 studies, mobile/reduced/no-JS states, timing validation and fallbacks. |
| M4 Interactive studio | **PASS** | Two studies, linked or independent clocks, play/pause/replay/scrub/still, keyboard and touch tests, copy edits applied to both studies, plan-hash-validated selection import/export, timing/motion mixing, filterable catalogue and study detail pages. Incompatible layout/palette/type swaps return a documented fallback. |
| M5 Full-page compiler | **PASS** | Four complete examples (Backstop, review tool, design studio, workshop) with distinct directions. Shared plan compiler, token resolution, portable previews, attribution, Markdown validation, DESIGN.md merge, cross-file consistency tests and a `tokens-shadcn.css` export (shadcn variables + Tailwind v4 `@theme inline` bridge) for Astro/shadcn projects. |
| M6 Agent interfaces | **PASS** | Ten stdio MCP tools (legacy four preserved), real SDK client tests, CLI for every essential operation, SKILL.md, client examples, project scoping, resources and cancellation validation. A real client also ran against the installed wheel from outside the repository. |
| M7 Browser review and repair | **PASS (local)** | Isolated worker process, exact-origin policy, stable rule IDs, evidence crops, job start/status/cancel, one job per project. All seven seeded defects are found and their repaired pages pass. Visual drift stays **UNKNOWN** without an approved baseline. |
| M8 Evaluation and hardening | **PARTIAL** | 197 tests pass including browser, property, security, accessibility, protocol and packaging checks. Performance measured. Eval viewer/scorer/report prepared with no human ratings. Controlled A/B/C comparison is **NOT RUN**. |
| M9 Packaging and release | **PASS (local)** | Wheel and sdist built; fresh-venv install outside the working tree verified; CLI, demo, catalogue and MCP client exercised from the wheel; static site rebuilt around the owner-supplied shadcn theme, with self-hosted OFL fonts, a dark-mode toggle and all internal links checked; docs and release report written. Public publication is an owner action. |

## Verified final results

- `pytest -q -m "not browser and not network"` (2026-12-15 local run): **203 passed, 1 skipped, 37 deselected**. The 2026-12-11 release-candidate record was 197 passed including browser tests. The skipped test is the optional live One Page Love smoke test, which runs only with `CUTLINE_ONEPAGELOVE_ENABLED=1` and network access.
- `pnpm --dir studio test`: **6 passed**. `pnpm --dir studio run typecheck`: pass.
- `python scripts/generate_schemas.py --check`: no drift.
- `python site/build.py --check`: 31 pages, all internal targets exist, no external asset referenced. The home page is then overwritten by the Vite React build (`npm --prefix site run build`, `emptyOutDir: false`); the Python pages are untouched.
- `cutline catalog validate`: all counts from records; public gate reported open.
- Performance (`docs/performance.md`, this machine: AMD Ryzen 7 4800H, WSL2 Linux, Python 3.12.3):
  - Local search p95: **65.5 ms** over 100 warm queries on 10,000 synthetic records (target < 200 ms). p50 47.47 ms, max 70.49 ms.
  - Two-study composition median: **15.51 ms** (target < 1000 ms).
  - Two-study portable HTML: **121,627 bytes** (target ≤ 2 MiB).
  - Page runtime gzip: **2,962 bytes** (target ≤ 40 KiB).
  - Synthetic records stay inside the benchmark process and are excluded from public counts.
- Browser review of the generated Backstop page: 0 fails; 1 honest unknown (`VISUAL.DRIFT`, no approved baseline).
- Real stdio client against the installed wheel: 14 tools registered; directions, search, check_motion, compose, select, export and draft all succeeded; image preview failed closed with `MISSING_BROWSER` when Playwright was absent.

## Known limits / external dependencies

- **Public live reference collection:** requires a curator to open real sites and record permission-aware observations. None were invented. Open.
- **One Page Love live integration:** the official endpoint was reached on 2026-12-12 with the pinned SDK; both tools were listed and a live search returned 3 link-only results inside the 8 s budget. The automated smoke test is skipped unless `CUTLINE_ONEPAGELOVE_ENABLED=1`.
- **Human evaluation:** two independent reference reviewers and three ratings per brief for the A/B/C comparison have not been performed. The harness says NOT RUN.
- **Visual drift:** no approved same-platform baseline.
- **Firefox and WebKit:** CI intent only; only Chromium ran locally.
- **Windows and macOS:** documented and in the CI matrix, but not exercised on this machine (WSL2 Linux).
- **Video evidence:** frame-sequence import is implemented; local video decoding is not enabled in this build.
- **Public publication, package name and domain availability:** owner actions.

## Next task

Owner review of the redesigned static site (`site/dist/`) and the release report, then publication decisions. No further local work is required for this scope. The highest-value remaining work is external: the reviewed live reference collection, human evaluation, and Firefox/WebKit plus Windows/macOS checks.
