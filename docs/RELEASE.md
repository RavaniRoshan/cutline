# Release report and final sign-off

**Cutline 0.1.0 · development release candidate · 11 December 2026**

Prepared locally. Nothing was published.

## Shortest working command

From a source checkout with the development dependencies installed:

```bash
uv run cutline demo --fixture backstop --offline
```

From an installed wheel:

```bash
cutline demo --fixture backstop --offline
```

## Where the results are

| Artifact | Path |
|---|---|
| The two studies | `artifacts/demo-backstop/studies.html` |
| The complete page | `artifacts/demo-backstop/preview.html` |
| Reference catalogue | `artifacts/demo-backstop/catalog/index.html` |
| Design / motion / page plans | `artifacts/demo-backstop/DESIGN.md`, `MOTION.md`, `PAGE.md` |
| Tokens and timeline | `artifacts/demo-backstop/tokens.css`, `timeline.json` |
| Brief and manifest | `artifacts/demo-backstop/brief.json`, `manifest.json` |
| Product site | `site/dist/index.html` |
| Wheel / source archive | `dist/cutline-0.1.0-py3-none-any.whl`, `dist/cutline-0.1.0.tar.gz` |

All HTML works from `file://` with no network. The two studies share the product facts, copy and primary action. The page embeds a working local budget example.

## Reproduce the verification

```bash
uv sync --all-extras --frozen
pnpm --dir studio install --frozen-lockfile
pnpm --dir studio build
uv run pytest -q
pnpm --dir studio test
uv run python scripts/generate_schemas.py --check
uv run cutline catalog validate
uv run python site/build.py --check
uv run python scripts/benchmark.py
```

A fresh environment is checked with:

```bash
uv venv /tmp/cutline-fresh/.venv
uv pip install --python /tmp/cutline-fresh/.venv/bin/python dist/cutline-0.1.0-py3-none-any.whl
cd /tmp/cutline-fresh
.venv/bin/cutline demo --fixture backstop --offline
```

## Test results

| Suite | Result |
|---|---|
| Python (unit, contracts, integration, adversarial, browser) | **197 passed, 1 skipped** (the optional live One Page Love smoke test) |
| Studio TypeScript (Vitest) | **6 passed** |
| Studio type check | pass |
| Schema drift | no drift |
| Static site link check | 31 pages, all internal targets exist, no external asset in Python pages (React home page loads captured remote media) |
| Fresh wheel install and real stdio MCP client | pass (14 tools registered; compose, select, export, draft, search, check_motion exercised) |
| Browser review of the generated page | 0 fails, 1 unknown (`VISUAL.DRIFT` without a baseline) |
| Seeded review defects | 7 of 7 found; all paired repairs pass |
| Accessibility scans (axe, studio and Backstop page) | no serious or critical violations; automated scans do not certify accessibility |

Performance on this machine (AMD Ryzen 7 4800H, WSL2 Linux, Python 3.12.3): local search p95 **65.5 ms** on 10,000 synthetic records over 100 warm queries; two-study composition median **15.51 ms**; portable two-study HTML **121,627 bytes**; page runtime **2,962 bytes gzip**. Full details in `docs/performance.md`.

## Actual catalogue counts

From `cutline catalog validate`:

| Measure | Count |
|---|---|
| Original studies | 12 |
| Original lessons | 12 |
| Direction families | 6 |
| Original recipes | 11 |
| Offline section roles | 7 |
| Live domains / live lessons | 0 / 0 |
| Live section roles | 0 |
| Live motion observations | 0 |

The public live-reference collection is **OPEN**: 0/30 live domains, 0/60 live lessons, 0/8 live section roles, 0/12 motion observations. Authored examples are never counted as live references. Synthetic performance records never enter these counts.

## Final sign-off checklist

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Start with one product sentence and no URLs, keys or paid gallery account | **PASS** | `tests/integration/test_service.py::test_one_sentence_with_no_urls_composes_two_studies`; offline demo |
| 2 | Search offline, see provenance, recover from a disabled provider | **PASS** | Local catalogue search; provider-disabled test keeps local results with a warning |
| 3 | Real counts, missing permissions and unverified observations separated from authored examples | **PASS** | `cutline catalog validate`; counts table above; public gate open |
| 4 | Same facts produce two meaningfully different studies, including mobile and static states | **PASS** | Studio pair; 12 studies across 5 purposes; browser tests at 320–1440 and static/no-JS |
| 5 | Selection or compatible mix survives export/import; stale selection conflicts | **PASS** | CLI import-selection test; stale plan hash returns `REVISION_CONFLICT`; studio import validation |
| 6 | All five purposes, six direction families and 12 original studies have reproducible coverage | **PASS** | Coverage contract test; catalogue counts |
| 7 | Motion plan names reason, trigger, curves, timings, sequence, interruption and fallback per scene | **PASS** | `MOTION.md`; motion-plan test |
| 8 | Selected page has complete content, working actions, accessible controls and deliberate feature treatments | **PASS** | Four full pages; simulator, diff, gallery, process; axe/keyboard tests |
| 9 | DESIGN.md, MOTION.md, PAGE.md, timeline, tokens, preview and manifest agree | **PASS** | `check_bundle` consistency tests; export manifest hashes |
| 10 | Legacy four tools and six additional calls work through a real stdio client; text-only workflow works | **PASS** | `tests/integration/test_mcp.py`; wheel client run; text-only `draft_brief`/search |
| 11 | Local review catches seeded problems, confirms repairs and keeps unknowns visible | **PASS** | Seven defect/repair pairs; `VISUAL.DRIFT` remains unknown |
| 12 | Sensitive material private; unsafe requests fail closed; distributable artifacts audited | **PASS** | Share export excludes brief/plan; traversal, symlink, script injection and archive tests; exact-origin target policy |
| 13 | Wheel installs outside the repository; demo runs from a local file; static site builds | **PASS** | Fresh venv wheel run; `file://` demo; `site/build.py --check` |
| 14 | Documentation includes Windows, WSL, macOS/Linux setup, troubleshooting and contribution | **PASS** | `docs/installation.md`, `troubleshooting.md`, `contributing.md` (Windows/macOS documented but not exercised here) |
| 15 | Automated evaluation fixtures and actual human results are separated; unperformed reviews are open | **PASS (human results NOT RUN)** | `eval/` harness, mock scorer test, report says NOT RUN; no ratings invented |
| 16 | Final report gives the shortest command, study/full-page locations, test results, risks and release gates | **PASS** | This document |

No checklist item is marked PASS on the strength of a mock or an unchecked screenshot. Items 3, 15 and the live collection have a deliberately open external portion, stated in their scope.

## Release readiness

| Gate | Status | What remains |
|---|---|---|
| Offline core workflow | **READY** | none |
| Two-study studio and full page | **READY** | none |
| MCP + CLI | **READY** | none |
| Local browser review | **READY** | visual-drift baseline is optional and not created |
| Wheel/sdist and static site | **READY (local)** | owner decides whether to publish |
| Public live reference collection | **BLOCKED** | curator review of real sites, permissions and 30 domains / 60 lessons / 8 roles / 12 motion observations |
| One Page Love live integration | **PASS (manual, 2026-12-12)** | Endpoint reached, both tools listed, 3 link-only results returned within the 8 s budget; the reproducible test is network-marked and skipped by default. |
| Human reference-quality review | **NOT RUN** | two independent reviewers for the 20 prompts |
| Controlled A/B/C page comparison | **NOT RUN** | ten briefs, three ratings each, real model runs |
| Firefox and WebKit | **NOT RUN locally** | CI compatibility job |
| Windows and macOS | **NOT RUN locally** | CI matrix; only WSL2 Linux was exercised here |
| Public publication | **OWNER ACTION** | package/domain availability and release decision |

## Remaining risks

- System fonts differ between machines, so pixel-level visual comparisons need a fixed platform and an approved baseline.
- Only Chromium was exercised locally. Firefox/WebKit behavior, especially SVG transforms and focus rings, is unverified.
- The One Page Love adapter has mock coverage but no live provider evidence.
- Human preference, comprehension and accessibility-with-users results do not exist. The harness is ready; the claims are not.
- The live reference collection is a development build. The offline original collection is complete and separately counted.
- Windows file locking and path handling are documented and included in CI, but not proven on this machine.
- Video evidence decoding is not enabled; frame-sequence import is.

## Conclusion

The runnable product and its local evidence are complete: 197 Python tests, 6 studio tests, a fresh wheel install, a real MCP client, reviewed defect fixtures, four full pages, a static site and reproducible performance measurements. A broader release claim still depends on the external collection, human evaluation and cross-browser/cross-platform checks listed above.
