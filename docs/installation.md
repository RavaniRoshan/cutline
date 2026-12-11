# Installation

Cutline runs locally. No account, API key or paid gallery is required for the core workflow.

## Requirements

- Python 3.12 (the tested version).
- A modern browser for the generated HTML.
- Optional: Node 20+ and pnpm for building the studio from source.
- Optional: Playwright Chromium for MCP image previews and browser review.

## From a wheel

```bash
python -m venv .venv
# Linux / macOS
. .venv/bin/activate
# Windows PowerShell
# .\.venv\Scripts\Activate.ps1

pip install cutline-0.1.0-py3-none-any.whl
cutline doctor
cutline demo --fixture backstop --offline
```

The wheel contains the compiled studio runtime, the packaged catalogue and the direction data. An installed user does not need Node.

For browser features:

```bash
pip install "cutline[browser]"
playwright install chromium
# If Chromium is already installed elsewhere:
# export CHROMIUM_PATH=/path/to/chrome        (Linux/macOS)
# $env:CHROMIUM_PATH="C:\path\to\chrome.exe"  (PowerShell)
```

## From source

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

A first-time builder creating the repository generates `uv.lock` and `studio/pnpm-lock.yaml` before using frozen installs.

## A project root

Cutline keeps generated state in `.cutline/` when a root is configured, and in the private per-user data directory otherwise.

```bash
cutline init --root .
cutline compose --brief examples/backstop/brief.json --pair signal,plate --root .
```

`.cutline/` is ignored by the supplied `.gitignore`. Add it to your own ignore file if you copy the project elsewhere.

## Paths with spaces

Quote every path:

```bash
cutline --root "/home/me/My Projects/cutline" demo --fixture backstop --offline --out "/home/me/My Projects/demo"
```

PowerShell:

```powershell
cutline --root "C:\Users\me\My Projects\cutline" demo --fixture backstop --offline --out "C:\Users\me\My Projects\demo"
```

## Windows and WSL

Cutline supports native Windows paths and WSL. Decide which environment owns the executable and the files:

- If the MCP client runs natively on Windows, register the Windows executable and Windows paths.
- If the client runs inside WSL, register the WSL executable and `/home/...` paths.
- Do not mix an executable from one environment with project files from another.

The default data directory is `%LOCALAPPDATA%\Cutline` on Windows, `~/Library/Application Support/Cutline` on macOS, and `$XDG_DATA_HOME/cutline` (or `~/.local/share/cutline`) on Linux/WSL. Override it with `CUTLINE_DATA_DIR`.

## Uninstall and data

```bash
pip uninstall cutline
# Remove private state only when you mean to:
# rm -rf ~/.local/share/cutline        (Linux)
# rm -rf "$LOCALAPPDATA/Cutline"       (Windows PowerShell)
```

Project revisions are retained until you remove them. `cutline cleanup` only lists or removes old exports, evidence and jobs by default, never revisions.
