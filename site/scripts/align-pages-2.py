import pathlib, re, json
ROOT = pathlib.Path(r"C:\Users\shiva\Downloads\cutline")
bp = ROOT/"site"/"build.py"
t = bp.read_text(encoding="utf-8")

# NAV: Directions lands on the gallery (same target as homepage menu), Home stays for palette only
t = t.replace('    ("Directions", "index.html#directions"),\n', '    ("Directions", "gallery.html"),\n')
# header nav skips Home (logo serves as home, like the homepage)
t = t.replace("        for label, href in NAV\n    )\n    command_links = [",
              "        for label, href in NAV if label != \"Home\"\n    )\n    command_links = [")

# FOOTER_GROUPS -> homepage-aligned groups
old_start = t.find("FOOTER_GROUPS = {")
old_end = t.find("}\n", old_start) + 2
new_groups = '''FOOTER_GROUPS = {
    "Directions": [
        ("Signal", "gallery.html"),
        ("Plate", "gallery.html"),
        ("Press", "gallery.html"),
        ("Atelier", "gallery.html"),
        ("Workbench", "gallery.html"),
        ("Story", "gallery.html"),
    ],
    "Studies": [
        ("Backstop pair", "demo/studies.html"),
        ("Gallery", "gallery.html"),
        ("Motion reference", "motion.html"),
        ("Interactive studio", "demo/studies.html"),
    ],
    "Product": [
        ("Two studies", "demo/studies.html"),
        ("Plan compiler", "docs/architecture.html"),
        ("Motion timeline", "motion.html"),
        ("Browser review", "docs/privacy.html"),
    ],
    "Agents": [
        ("Quick start", "docs/quickstart.html"),
        ("MCP tools", "docs/mcp.html"),
        ("CLI", "docs/cli.html"),
        ("Architecture", "docs/architecture.html"),
    ],
    "Exports": [
        ("DESIGN.md", "docs/index.html"),
        ("MOTION.md", "motion.html"),
        ("PAGE.md", "docs/index.html"),
        ("tokens.css", "docs/shadcn-astro.html"),
        ("timeline.json", "motion.html"),
    ],
    "Showcase": [
        ("Gallery", "gallery.html"),
        ("Motion index", "motion.html"),
        ("Interactive demo", "demo/studies.html"),
    ],
    "Project": [
        ("Release report", "docs/release.html"),
        ("Build status", "docs/status.html"),
        ("Contributing", "docs/contributing.html"),
        ("Changelog", "docs/changelog.html"),
    ],
    "Resources": [
        ("Quick start", "docs/quickstart.html"),
        ("CLI guide", "docs/cli.html"),
        ("MCP spec", "docs/mcp.html"),
        ("Providers", "docs/providers.html"),
        ("Privacy rules", "docs/privacy.html"),
    ],
    "Open source": [
        ("GitHub", "https://github.com/RavaniRoshan/cutline"),
        ("Apache-2.0", "https://github.com/RavaniRoshan/cutline"),
        ("Release notes", "docs/changelog.html"),
    ],
    "Honest status": [
        ("Build status", "docs/status.html"),
        ("Release report", "docs/release.html"),
        ("Troubleshooting", "docs/troubleshooting.html"),
    ],
}
'''
t = t[:old_start] + new_groups + t[old_end:]

# clone_columns + github icon generation after footer_cols
anchor = '    return f"""<!doctype html>'
github_svg = json.loads((ROOT/"site/src/sections/footer/data.json").read_text(encoding="utf-8"))["icons"][1]["svg"]
insert = f'''    GITHUB_ICON = {github_svg!r}
    clone_group_columns = [["Directions", "Studies"], ["Product", "Agents", "Exports"], ["Showcase", "Project"], ["Resources"], ["Open source", "Honest status"]]
    clone_columns = "".join(
        '<div class="clone-col">'
        + "".join(
            f'<section class="clone-group"><h3>{{esc(g)}}</h3><ul>'
            + "".join(f'<li><a href="{{up}}{{href}}">{{esc(label)}}</a></li>' for label, href in FOOTER_GROUPS[g])
            + "</ul></section>"
            for g in cols
        )
        + "</div>"
        for cols in clone_group_columns
    )
'''
assert anchor in t
t = t.replace(anchor, insert + anchor, 1)

# Header block replacement
old_header_start = t.find('<header class="site-header">')
old_header_end = t.find("</header>", old_header_start) + len("</header>")
new_header = '''<header class="site-header">
  <nav class="command-bar" aria-label="Primary">
    <a class="brand" href="{up}index.html"><img class="brand-mark" src="{up}assets/logo-mark.svg" alt=""/>Cutline</a>
    <div class="site-nav">{nav_links}</div>
    <details class="command" id="command">
      <summary aria-label="Open navigation and page search (⌘K)"><span class="command-mobile-label">Menu</span><span aria-hidden="true">⌘</span><kbd>K</kbd></summary>
      <div class="command-panel">
        <div class="command-search-row"><label class="visually-hidden" for="command-search">Filter pages</label><input id="command-search" type="search" placeholder="Filter pages…" autocomplete="off"><span class="command-hint">ESC</span></div>
        <ul class="command-list" id="command-list">{command_items}</ul>
        <p class="command-note" id="command-empty" hidden>No page matches.</p>
        <p class="command-note">Arrow keys move · Enter opens · ⌘K or Ctrl+K</p>
      </div>
    </details>
    <div class="header-actions">
      <a class="nav-github" href="https://github.com/RavaniRoshan/cutline" rel="noopener noreferrer">GitHub <span aria-hidden="true">↗</span></a>
      <a class="nav-try" href="{up}demo/studies.html">Try demo</a>
    </div>
  </nav>
  <div class="scroll-progress" aria-hidden="true"><span id="scroll-progress-bar"></span></div>
</header>'''
t = t[:old_header_start] + new_header + t[old_header_end:]

# Footer block replacement (horizon div + old footer)
foot_start = t.find('<div class="horizon-transition" aria-hidden="true"></div>')
foot_end = t.find("</footer>", foot_start) + len("</footer>")
new_footer = '''<footer class="site-footer-clone" id="site-index">
  <div class="clone-top">
    <a class="clone-brand" href="{up}index.html"><img src="{up}assets/logo-mark.svg" alt=""/>cutline</a>
    <div class="clone-socials"><a href="https://github.com/RavaniRoshan/cutline" aria-label="GitHub" rel="noopener noreferrer">{GITHUB_ICON}</a></div>
  </div>
  <div class="clone-columns">{clone_columns}</div>
  <div class="clone-bottom"><span>© 2026 Cutline · Apache-2.0 · Open source · Local-first · No analytics</span><span>One brief in. Two real directions, verified in the browser.</span></div>
  <div class="clone-wordmark-wrap" aria-hidden="true"><div class="clone-wordmark">cutline</div></div>
</footer>'''
t = t[:foot_start] + new_footer + t[foot_end:]
bp.write_text(t, encoding="utf-8")
print("build.py aligned")

# site.css typography alignment
css = ROOT/"site"/"src"/"site.css"
c = css.read_text(encoding="utf-8")
pairs = [
    ("--font-editorial: 'Fraunces', var(--font-serif);", "--font-editorial: 'Plus Jakarta Sans', sans-serif; /* aligned to homepage type system */"),
    (".editorial-word {\n  font-family: var(--font-editorial);\n  font-weight: 400;\n  font-style: italic;",
     ".editorial-word {\n  font-family: var(--font-editorial);\n  font-weight: 700;\n  font-style: normal;"),
    ("h1, h2 {\n  font-family: var(--font-display);\n  font-weight: 400;",
     "h1, h2 {\n  font-family: var(--font-display);\n  font-weight: 700;"),
    ("h3 { font-size: 1.25rem; font-weight: 500;", "h3 { font-size: 1.25rem; font-weight: 600;"),
    (".eyebrow {\n  display: inline-flex;\n  align-items: center;\n  gap: .5rem;\n  font: 500 .74rem/1.4 var(--mono);\n  letter-spacing: .07em;\n  text-transform: uppercase;",
     ".eyebrow {\n  display: inline-flex;\n  align-items: center;\n  gap: .5rem;\n  font: 600 .85rem/1.4 var(--font-display);\n  letter-spacing: .01em;\n  text-transform: none;"),
    (".mini-label {\n  font: 500 .72rem/1.45 var(--mono);",
     ".mini-label {\n  font: 600 .72rem/1.45 var(--font-display);"),
    ("  border-radius: var(--r-pill);\n  background: var(--primary);\n  color: var(--primary-foreground);\n  text-decoration: none;\n  font-size: .9rem;\n  font-weight: 500;",
     "  border-radius: 14px;\n  background: var(--primary);\n  color: var(--primary-foreground);\n  text-decoration: none;\n  font-size: .9rem;\n  font-weight: 600;"),
    (".button:hover { transform: translateY(-1px); background: var(--color-black); border-color: var(--color-black); }",
     ".button:hover { transform: translateY(-1px); background: #9a3d0e; border-color: #9a3d0e; }"),
    (".dark .button:hover { background: #e8ecf7; border-color: #e8ecf7; }",
     ".dark .button:hover { background: #f9ae7c; border-color: #f9ae7c; }"),
]
for a, b in pairs:
    if a not in c: print("MISS css:", a[:60])
    c = c.replace(a, b)
css.write_text(c, encoding="utf-8")
print("site.css typography aligned")
