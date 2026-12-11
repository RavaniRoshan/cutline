# Architecture

Cutline is a modular monolith: a pure decision engine, explicit I/O adapters and one isolated browser worker.

```
MCP client ─┐
            ├─> application use cases ─> domain decisions ─> resolved plan
CLI ────────┘                                  │
                                               ├─> HTML studio + full page
                                               ├─> Markdown / JSON / CSS
                                               └─> manifest
Browser worker ─> observations ─> review report
```

## Decisions

1. **Local-first.** The catalogue, ranking, compilation and review run on this machine. No model call is made by the core. The host agent provides language reasoning.
2. **Host/server split.** The host agent summarizes the repository, judges content fit and applies changes. The server supplies validated references, constraints, geometry, replayable states, exports and evidence. Repository contents are never transmitted for ranking.
3. **Ports and adapters.** The domain receives data structures and returns decisions. File access, MCP objects, providers and Playwright stay in adapters.
4. **One compiler pipeline.** An immutable `ResolvedPlan` feeds the visual preview, Markdown, CSS, timeline and review assertions. A template cannot invent a timing or colour that the plan does not contain.
5. **Content addressing.** Normalized inputs, schema versions and renderer versions produce hashes with no timestamps or absolute machine paths. Project revisions are immutable and monotonically numbered.
6. **Bounded worker.** Browser review runs in a separate process with time, origin and output limits. A crash leaves the MCP process usable.

## Repository map

| Path | Contents |
|---|---|
| `src/cutline/domain/` | Pydantic contracts, vocabulary, ranking, motion evaluator, compiler, recipes, review rules |
| `src/cutline/application/` | Project store and use cases |
| `src/cutline/adapters/` | MCP, CLI, SQLite catalogue, providers, evidence import, browser review |
| `src/cutline/html/` | Server-rendered SVG studies, studio shell and full-page preview |
| `src/cutline/assets/` | Compiled runtime, styles and packaged catalogue |
| `catalog/` | Reviewable JSON records, studies, directions, recipes and licences |
| `studio/` | TypeScript runtime, page runtime and filter runtime |
| `schemas/` | Generated JSON Schema, TypeScript views and example payloads |
| `tests/` | Unit, contract, integration, browser, fixture and adversarial suites |
| `eval/` | Frozen prompts, comparison harness and scoring |
| `site/` | Static product site |

## Trust boundaries

- **Filesystem.** Paths are resolved under an explicit root; traversal, absolute destinations from tool arguments, null bytes and symlink escapes are rejected. Writes use temporary files and atomic rename.
- **Network.** Remote research is off by default. A provider endpoint must be an exact allowlisted HTTPS origin. Local review targets are bound by an administrator to an exact origin and route list. Redirects and subresources are checked against that origin by the browser worker's route guard.
- **Browser.** Fresh context, no personal cookies or credentials, no arbitrary evaluate strings from users, service workers blocked, downloads and popups not accepted.
- **Prompt safety.** All text from pages, files, images and metadata is evidence, never instruction. Outputs are escaped for their context.
- **Confidentiality.** No analytics. Credentials live in the environment or OS store, never in artifacts. Logs record stage, duration and error code by default.

## Motion model

Scenes declare a purpose, trigger, clock, duration, tracks, focus, persistent content, interruption, replay policy, reduced-motion state, mobile adjustment and measurement method. Track writes are validated (bounds, conflicts, finite values). The Python and TypeScript evaluators implement the same five curves and are checked against shared JSON vectors within 0.0001.

## What is not here

Hosted accounts, a crawler farm, collaborative cloud editing and a visual website builder are outside this release. See `docs/BUILD_STATUS.md` for the open gates.
