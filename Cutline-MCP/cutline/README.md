# Cutline

An open-source local MCP prototype for landing-page direction. The first study uses a fictionalized Backstop request trace to explain an AI spending cap. It illustrates a concept and makes no claims about real usage.

## Try it in a browser

Open Cutline.html locally in a modern browser with JavaScript enabled. Switch between Precise, Considered and Energetic. Scrub the two-second timeline, edit the product labels or export a Markdown brief. The diagrams depict a checkpoint. Editing labels leaves the geometry intact. The standalone preview needs JavaScript, even in still mode.

## Use with a coding agent

From the extracted cutline folder on Linux, WSL or macOS, use Python 3.11 or 3.12. The first setup downloads the Python SDK and its dependencies.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python test_mcp.py
```

Choose the client you use. Keep this directory in place after registering the server.

```sh
codex mcp add cutline -- "$PWD/.venv/bin/python" "$PWD/server.py"
```

```sh
claude mcp add --transport stdio --scope user cutline -- "$PWD/.venv/bin/python" "$PWD/server.py"
```

For a native Windows client use PowerShell in the extracted folder.

```powershell
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe test_mcp.py
codex mcp add cutline -- "$PWD\.venv\Scripts\python.exe" "$PWD\server.py"
```

Restart the client. Paste the following request. The optional workflow in skills/cutline/SKILL.md can also be copied into your agent's skills directory.

> Use Cutline to design the landing page for this repository. Read the product first. Find a moment that proves its value. Use find_directions and explain which reference answers which design question. Inspect the example frames if you can see images. Pick a direction, adapt draft_brief to this product, then implement the page. Test the real build on mobile and desktop with reduced motion. Run check_motion using only observed values and fix the issues.

## Optional broader discovery

For current references alongside the offline studies, you can register the official [One Page Love MCP](https://onepagelove.com/mcp) separately.

```sh
codex mcp add onepagelove --url https://api.onepagelove.com/mcp
```

Ask your agent to use One Page Love for the hero and feature examples and Cutline for direction. The host coordinates both servers. The external service has its own access conditions and logs searches. Keep private product details out of those queries.

## What's included

- find_directions ranks three studies by matching words. It surfaces up to two study links per direction from nine curated links. A section hint reorders links.
- preview_direction returns one PNG or three original rendered frames of the Backstop study.
- draft_brief returns two Markdown strings for the host to save, with timelines for limit, compare, transform, sequence or static. Only the limit study has visual previews. Every timing is authored.
- check_motion checks values you supply. Its thresholds are project preferences. It cannot inspect a page or measure emotional reactions.

The server uses stdio. It reads bundled files only. There is no subscription, hosted database, telemetry or model call in this package. The coding client and optional external providers may have their own costs. No third-party gallery images or recordings are bundled.

## Development

The catalog lives in the catalog script element in Cutline.html. Regenerate the PNGs after changing the demo. The optional browser test needs Playwright and Chromium.

```sh
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install chromium
.venv/bin/python render.py
.venv/bin/python test_mcp.py
```

Set CHROMIUM_PATH to use an installed Chromium binary. The SDK test runs a real client and server over stdio. The browser test checks three widths, reduced motion and Markdown download. Tested here with Python 3.12 and Chromium. Client-specific setup commands are provided as integration instructions.

## License

Apache-2.0 for the original code, sample graphics and writing in this distribution. External sites and their assets remain subject to their own terms. Cutline is a working title.
