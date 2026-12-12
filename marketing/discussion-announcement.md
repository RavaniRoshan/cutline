## Cutline v0.1.0-rc.1

The first public pre-release is out: [Cutline v0.1.0-rc.1](https://github.com/RavaniRoshan/cutline/releases/tag/v0.1.0-rc.1). It is a development build, not a general-availability claim.

**What you can do today**

- Open the [two-study studio](https://ravaniroshan.github.io/cutline/demo/studies.html) and switch between a boundary trace and an instrument scale for the same Backstop brief.
- Run `cutline demo --fixture backstop --offline` and open the full page, DESIGN.md, MOTION.md, PAGE.md, tokens and timeline.
- Connect the ten-tool MCP server to Claude Code, Codex, Cursor or another client: `cutline serve --stdio`.
- Export a shadcn/Tailwind v4 token file for an Astro + shadcn project.

**Install the pre-release**

```bash
python -m venv .venv
. .venv/bin/activate
pip install cutline-0.1.0-py3-none-any.whl
cutline doctor
cutline demo --fixture backstop --offline
```

**Still open**

The public live-reference collection has zero reviewed sources. Human preference and comprehension have not been measured. Firefox/WebKit and Windows/macOS were not exercised on the build machine. These are listed in the [release report](https://ravaniroshan.github.io/cutline/docs/release.html), not hidden.

**What I want from you**

Look at the two studies and answer one question: can you explain why they are different without reading the labels? Use **Ideas** for improvements, **Q&A** for setup problems, and **Show and tell** if you build something with it.
