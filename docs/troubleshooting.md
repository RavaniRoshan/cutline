# Troubleshooting

## `doctor` says the browser is missing

Preview images and review need Chromium:

```bash
uv run playwright install chromium
# or point at an existing install
export CHROMIUM_PATH=/path/to/chrome
```

Everything else - search, composition, exports, static HTML - works without a browser. The MCP image preview returns a clear `MISSING_BROWSER` error with this recovery command.

## `mcp<2` vs `mcp` 2.x

Cutline pins the official SDK at `mcp==1.29.0`, which provides `mcp.server.fastmcp.FastMCP`. The 2.x SDK renamed it to `MCPServer`. Do not upgrade the pin without migrating both the adapter and the protocol tests. `uv sync --frozen` restores the tested version.

## The studio looks unstyled or has no playback

- In a source checkout, run `pnpm --dir studio build` and copy the result with `uv run python scripts/sync_packaged_assets.py` if needed.
- Check `cutline doctor` for `studio build: yes`.
- The generated file works from `file://`; no server is required. If a corporate browser blocks inline scripts, the settled studies, copy and actions still render.

## Search index is corrupt

The index is disposable:

```bash
cutline catalog build
```

If that fails, Cutline falls back to deterministic in-memory lookup. Your catalogue and project revisions are not touched.

## `REVISION_CONFLICT`

Another revision was created after you read the project. Reload the latest candidates, then select again. Cutline never overwrites a newer revision.

## A selection import says the plan hash does not match

The studies were regenerated after the selection was made. Importing cannot reconstruct the old plan. Reopen the latest studies and choose again. Copy edits in the imported file are preserved as data only after an explicit recompile.

## `DESIGN.md already exists`

Export with `--out-dir` writes `DESIGN.candidate.md` and `DESIGN.diff` instead of replacing your file. Re-run with `--merge-design` to merge explicitly. Token conflicts are recorded in `DESIGN.merge.json`; existing values win until you decide otherwise.

## Paths with spaces

Quote the path in every shell. Use `--root "/path with spaces/project"` and pass absolute paths only where the CLI documents them. MCP tool arguments never accept arbitrary absolute destinations.

## Windows

- Use PowerShell quoting: `cutline --root "C:\Users\me\My Project" ...`.
- If the client runs natively on Windows, register the Windows `cutline.exe`.
- If the client runs in WSL, register the WSL executable and WSL paths. Do not mix them.
- `CUTLINE_DATA_DIR` may be set to a short path if your user directory is deep.

## Permission denied

Cutline creates private state with mode 0700 on POSIX. If the directory is owned by another user, choose a new location:

```bash
export CUTLINE_DATA_DIR="$HOME/.local/share/cutline"
```

Do not run the server with elevated privileges.

## Remote references do not appear

Remote research is off by default. Check `cutline doctor` and [providers.md](providers.md). A provider failure returns local results with a warning; it does not block composition.

## Fonts differ from the reference

Cutline uses system font stacks. A different operating system will render different glyphs. That is expected; no web font is requested. Use a bundled font only if you record its redistribution rights.

## Still stuck

Include the exact command, the exit code, the redacted error code and `cutline doctor --json` output in an issue. Never paste an API key, a private brief or a full captured page.
