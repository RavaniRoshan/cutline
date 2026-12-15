import pathlib
ROOT = pathlib.Path(r"C:\Users\shiva\Downloads\cutline")

def sub(path, pairs):
    t = path.read_text(encoding="utf-8")
    for a, b in pairs:
        n = t.count(a)
        print(f"{path.name}: {a[:50]!r} x{n}")
        t = t.replace(a, b)
    path.write_text(t, encoding="utf-8")

# build.py: dot-shader canvases + script + copy list + inline theme script
sub(ROOT/"site"/"build.py", [
    ('<script src="{up}assets/ascii-shader.js" defer></script>',
     '<script src="{up}assets/ascii-shader.js" defer></script>\n<script src="{up}assets/dot-shader.js" defer></script>'),
    ("hero-ascii-canvas hero-ascii-banner", "dot-shader-canvas dot-shader-banner"),
    ('<canvas class="hero-ascii-canvas" data-ascii-shader data-ascii-variant="hero" data-ascii-mode="signal" data-testid="hero-ascii-canvas" aria-hidden="true"></canvas>',
     '<canvas class="dot-shader-canvas" data-dot-shader data-dot-variant="hero" data-dot-mode="signal" data-testid="dot-shader-canvas" aria-hidden="true"></canvas>'),
    ("hero-ascii-canvas", "dot-shader-canvas"),
    ("data-ascii-shader", "data-dot-shader"),
    ("data-ascii-variant", "data-dot-variant"),
    ("data-ascii-mode", "data-dot-mode"),
    ('"tactile-spaceui.js", "favicon.svg", "logo-mark.svg", "og.png"',
     '"tactile-spaceui.js", "dot-shader.js", "favicon.svg", "logo-mark.svg", "og.png"'),
    ('<script>document.documentElement.classList.add("js");</script>',
     '<script>document.documentElement.classList.add("js");try{document.documentElement.classList.toggle("dark",localStorage.getItem("cutline-theme")==="dark")}catch(e){}</script>'),
])

# site.css: canvas class selectors follow the new names (keep dark/media rules)
sub(ROOT/"site"/"src"/"site.css", [
    (".hero-ascii-banner", ".dot-shader-banner"),
    (".hero-ascii-canvas", ".dot-shader-canvas"),
    ("/* Cutline product site — see repo-root DESIGN.md.", "/* Cutline product site — see repo-root DESIGN.md."),
])

# motion-gsap: parallax follows the dot canvases too
sub(ROOT/"site"/"src"/"motion-gsap.js", [
    ('document.querySelectorAll("canvas[data-ascii-shader]")',
     'document.querySelectorAll("canvas[data-dot-shader], canvas[data-ascii-shader]")'),
    ("/* 3. Hero ASCII shader, grid & proof-stage depth parallax ------------- */",
     "/* 3. Hero dot-field shader, grid & proof-stage depth parallax ----------- */"),
])
print("done")
