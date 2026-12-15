/*
 * Cutline dot-field shader — the one canvas system behind every page hero.
 * The homepage hero paints the same dot field natively in React (dark band,
 * warm-white dots); content pages (gallery, motion, docs, studies, 404)
 * paint it here on light surfaces. Both are driven by the shared field
 * math in ascii-shader.js (CutlineAsciiMath): per-cell energy + phase set
 * dot size and colour, the legibility mask keeps copy zones quiet.
 *
 * Rules (DESIGN.md): DPR capped at 1.5, animation pauses off-screen and
 * when the document is hidden, reduced-motion users get one static frame
 * at the settled beat (1260 ms), pointer input is passive.
 */
(() => {
  const math = globalThis.CutlineAsciiMath;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");

  function paintFrame(ctx, canvas, time, pointer) {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    ctx.clearRect(0, 0, w, h);
    const spacing = 14;
    const isDark = document.documentElement.classList.contains("dark");
    const variant = canvas.dataset.dotVariant || "hero";
    const mode = canvas.dataset.dotMode || "signal";
    for (let y = spacing / 2; y < h; y += spacing) {
      for (let x = spacing / 2; x < w; x += spacing) {
        const nx = x / w, ny = y / h;
        let color, alpha;
        if (math) {
          const cell = math.evaluateCell(nx, ny, time, pointer, variant, mode);
          const mask = math.computeLegibilityMask(nx, ny, variant);
          color = math.pickColor(cell.phase, isDark, cell.energy, mode);
          alpha = (0.15 + 0.85 * cell.energy) * (0.25 + 0.75 * mask);
          var radius = 0.7 + cell.energy * 2.1;
        } else {
          // Fallback field if the math library failed to load.
          const glow = Math.exp(-(((nx - pointer.x) ** 2) + ((ny - pointer.y) ** 2)) * 6);
          const tw = 0.5 + 0.5 * Math.sin(time * 1.7 + (x * 0.31 + y * 0.17));
          color = glow > 0.35 ? "rgba(213,94,30,0.85)" : "rgba(26,23,24,0.55)";
          alpha = 0.25 + tw * 0.45 + glow * 0.4;
          var radius = 0.8 + tw * 1.4;
        }
        ctx.globalAlpha = Math.max(0, Math.min(1, alpha));
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(x, y, radius, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.globalAlpha = 1;
  }

  function mount(canvas) {
    const host = canvas.closest("section") || canvas.parentElement;
    const ctx = canvas.getContext("2d");
    if (!ctx || !host) return;
    let pointer = { x: 0.72, y: 0.48, active: 0 };
    let visible = true, raf = 0, last = 0;
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);

    const size = () => {
      canvas.width = Math.max(1, Math.round(canvas.clientWidth * dpr));
      canvas.height = Math.max(1, Math.round(canvas.clientHeight * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    const ro = new ResizeObserver(size);
    ro.observe(canvas);
    size();

    const onMove = (e) => {
      const r = host.getBoundingClientRect();
      pointer = { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height, active: 1 };
    };
    host.addEventListener("pointermove", onMove, { passive: true });

    if (reduced.matches) {
      paintFrame(ctx, canvas, 1.26, pointer); // settled frame, no loop
      return;
    }

    const io = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; }, { threshold: 0 });
    io.observe(canvas);

    const loop = (now) => {
      raf = requestAnimationFrame(loop);
      if (!visible || document.hidden || now - last < 33) return; // ~30 fps cap
      last = now;
      paintFrame(ctx, canvas, now / 1000, pointer);
    };
    raf = requestAnimationFrame(loop);

    reduced.addEventListener?.("change", () => {
      cancelAnimationFrame(raf);
      paintFrame(ctx, canvas, 1.26, pointer);
    });
  }

  document.querySelectorAll("canvas[data-dot-shader]").forEach(mount);
})();
