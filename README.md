# Cutline

**Give your coding agent an art director.**

Cutline is a free, open-source, local-first art direction and motion design assistant for coding agents. Start with one sentence about a product. Cutline finds relevant references without asking for URLs, composes two materially different studies of the same story, records a direction choice and compiles the choice into a complete page plan, portable HTML preview, design tokens and Markdown handoff.

It is a working title. The product is developed against the specification in [plan.md](plan.md); progress and exact gates live in [docs/BUILD_STATUS.md](docs/BUILD_STATUS.md).

## What it does

- **Two studies, same facts.** Every pair shares the product copy, evidence labels and primary action. Composition, visual device and motion sequence differ.
- **Local by default.** The catalogue, search, ranking, compilation and review run on your machine. No account, API key or paid gallery is required.
- **Motion with a reason.** Each scene names its trigger, tracks, curves, interruption, reduced-motion state and fallback. All timings are authored, never presented as measurements of a reference site.
- **Honest evidence.** Illustrative examples are labeled. A live reference is never invented. Missing measurements stay unknown.
- **Agent handoff.** Ten MCP tools for clients that support MCP, and an equivalent CLI for everything else.
- **A real received page.** `preview.html` is a complete responsive page with working navigation, a labeled example, accessible controls and a settled state that is readable without JavaScript.

## Quick start (source checkout)

```bash
uv sync --all-extras --frozen
pnpm --dir studio install --frozen-lockfile
pnpm --dir studio build
uv run playwright install chromium
uv run cutline doctor
uv run cutline catalog validate
uv run cutline catalog build
uv run cutline demo --fixture backstop --offline
uv run pytest
pnpm --dir studio test
```

Open `artifacts/demo-backstop/studies.html` in a browser. It works from `file://` with no network.

A pip equivalent, once a wheel exists:

```bash
python -m venv .venv
. .venv/bin/activate
pip install cutline
cutline doctor
cutline demo --fixture backstop --offline
```

PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install cutline
cutline doctor
cutline demo --fixture backstop --offline
```

## Use with a coding agent

Register the stdio server with your client. The commands below are documented for the client names shown; verify the current client syntax before release.

```bash
codex mcp add cutline -- cutline serve --stdio
claude mcp add --transport stdio cutline -- cutline serve --stdio
```

Client-neutral configuration:

```json
{
  "mcpServers": {
    "cutline": {
      "command": "cutline",
      "args": ["serve", "--stdio"]
    }
  }
}
```

The companion instructions in [skills/cutline/SKILL.md](skills/cutline/SKILL.md) work without MCP by calling the same operations through the CLI.

## Without an agent

```bash
cutline search "developer tool that stops spending" --section hero --offline
cutline compose --brief examples/backstop/brief.json --pair signal,plate --offline
cutline select --project backstop-example --revision 1 --candidate c-signal-boundary-trace
cutline export --project backstop-example --revision 2 --profile share
cutline review --project backstop-example --revision 2 --target demo
```

## What is local and what is optional

The core package makes no model call and sends no repository content anywhere. The host agent provides language reasoning. Remote reference discovery is disabled by default and, when enabled, receives only normalized query facets through a configured provider. One Page Love can be registered as a separate MCP server; Cutline keeps its results temporary unless the provider permits retention.

No third-party gallery images or recordings are bundled. Original Cutline studies use original SVG geometry and system font stacks. See [docs/providers.md](docs/providers.md) and [docs/privacy.md](docs/privacy.md).

## Repository map

```
src/cutline/          Python package: domain, application, adapters, HTML renderers
studio/               TypeScript studio runtime (strict mode, esbuild)
catalog/              Reviewable direction, study, section, recipe and licence records
schemas/              Generated JSON Schema and TypeScript contracts
examples/             Backstop, review tool, design studio and workshop fixtures
tests/                Unit, contract, integration, browser, fixture and adversarial suites
eval/                 Discovery prompts, comparison harness and scoring templates
site/                 Static product site (no backend)
docs/                 Installation, architecture decisions, privacy, contribution, status
skills/cutline/       Client-independent orchestration instructions
```

## Status

The implementation is a development release candidate. The offline original collection is complete; the public live-reference collection is intentionally open until real reviewed sources exist. The final report is [docs/RELEASE.md](docs/RELEASE.md), with the resumable checkpoint in [docs/BUILD_STATUS.md](docs/BUILD_STATUS.md) and measured budgets in [docs/performance.md](docs/performance.md).

Verified in this build: 189 Python tests, 6 studio tests, a fresh wheel install outside the repository, a real stdio MCP client, four complete example pages, and a static site whose internal links all resolve. Open external gates: the live reference collection, human evaluation, Firefox/WebKit, Windows/macOS, and a live One Page Love check.

## License

Apache-2.0 for the original implementation, geometry and writing. External sites and their assets remain subject to their own terms. Cutline is not affiliated with the products or studios named in its examples; those examples are clearly labeled.
