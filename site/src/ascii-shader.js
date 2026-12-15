/*
 * Cutline animated chromatic prism + multi-mode ASCII shader engine.
 * Combines drifting luminous prism light ribbons with 4 direction-synced
 * mathematical ASCII contour fields, pointer magnetic ripple, click shockwave,
 * IntersectionObserver pause, and prefers-reduced-motion compliance.
 * Zero external dependencies.
 */
(() => {
  const MODES = {
    signal: {
      label: "Precise",
      ramp: "  ·.,:-=+*#%",
      lightStops: [
        [70, 165, 216],  /* active sky blue */
        [108, 146, 232], /* crisp periwinkle */
        [62, 166, 158],  /* seafoam */
        [192, 122, 180], /* orchid prism */
      ],
      darkStops: [
        [110, 206, 252], /* luminous ice sky */
        [152, 186, 255], /* bright periwinkle */
        [124, 236, 220], /* mint prism */
        [228, 168, 220], /* orchid light */
      ],
      glowLight: ["rgba(185,206,248,0.44)", "rgba(182,241,233,0.42)", "rgba(218,167,210,0.34)"],
      glowDark: ["rgba(70,165,216,0.26)", "rgba(124,236,220,0.18)", "rgba(192,122,180,0.22)"],
    },
    plate: {
      label: "Considered",
      ramp: "  ·.─~≈+◦#",
      lightStops: [
        [84, 108, 142],  /* editorial slate */
        [98, 142, 198],  /* calm cobalt */
        [82, 154, 140],  /* quiet sage */
        [164, 134, 114], /* warm limestone */
      ],
      darkStops: [
        [164, 192, 232],
        [136, 186, 242],
        [134, 214, 198],
        [224, 194, 168],
      ],
      glowLight: ["rgba(196,214,242,0.42)", "rgba(208,236,226,0.40)", "rgba(232,216,198,0.36)"],
      glowDark: ["rgba(104,142,196,0.24)", "rgba(116,188,174,0.18)", "rgba(182,150,126,0.20)"],
    },
    press: {
      label: "Energetic",
      ramp: "  ·:/\\=+*#%@",
      lightStops: [
        [52, 122, 232],  /* kinetic cobalt */
        [34, 168, 190],  /* vivid cyan */
        [212, 98, 132],  /* signal rose */
        [124, 96, 224],  /* ultraviolet accent */
      ],
      darkStops: [
        [104, 178, 255],
        [94, 228, 242],
        [250, 142, 174],
        [176, 152, 255],
      ],
      glowLight: ["rgba(154,194,255,0.46)", "rgba(156,236,246,0.42)", "rgba(244,174,202,0.38)"],
      glowDark: ["rgba(56,132,242,0.30)", "rgba(56,212,226,0.22)", "rgba(222,102,148,0.24)"],
    },
    atelier: {
      label: "Atelier",
      ramp: "  ·.,:;~*✦◈",
      lightStops: [
        [174, 108, 168], /* atelier orchid */
        [102, 126, 212], /* dusk indigo */
        [78, 164, 148],  /* verdigris */
        [196, 146, 86],  /* champagne ochre */
      ],
      darkStops: [
        [232, 166, 224],
        [162, 184, 255],
        [136, 228, 208],
        [242, 198, 138],
      ],
      glowLight: ["rgba(228,184,224,0.44)", "rgba(188,202,248,0.40)", "rgba(244,218,176,0.38)"],
      glowDark: ["rgba(196,118,188,0.28)", "rgba(116,142,232,0.22)", "rgba(216,164,102,0.20)"],
    },
  };

  const RAMP = MODES.signal.ramp;
  const clamp01 = (v) => (v < 0 ? 0 : v > 1 ? 1 : v);

  function getMode(modeKey) {
    return MODES[modeKey] || MODES.signal;
  }

  /* Smooth asymmetric legibility clearing: keeps headline text razor sharp while letting the shader shine across the hero */
  function computeLegibilityMask(nx, ny, variant) {
    const edgeX = clamp01(Math.min(nx, 1 - nx) / 0.08);
    const edgeY = clamp01(Math.min(ny, 1 - ny) / 0.10);
    const edge = edgeX * edgeY;

    if (variant === "stage") {
      /* Dark obsidian stage behind centered workbench: glow strongest along flanks & bottom horizon */
      const cx = Math.abs(nx - 0.5) * 2;
      const flank = clamp01(0.32 + cx * 0.78);
      const bottomLift = clamp01(0.58 + ny * 0.52);
      return clamp01(edge * flank * bottomLift);
    }

    if (variant === "banner") {
      const leftClear = clamp01((nx - 0.16) / 0.44);
      return edge * (0.26 + 0.74 * leftClear);
    }

    /* Asymmetric desktop hero: soften directly behind left editorial headline (centered around nx=0.28, ny=0.38)
       and keep a gentle breath near top-center, while letting right prism field & upper/lower flanks glow boldly. */
    const dx = (nx - 0.30) / 0.30;
    const dy = (ny - 0.36) / 0.32;
    const distSq = dx * dx + dy * dy;
    const editorialClear = clamp01((distSq - 0.38) / 0.78);
    const rightBoost = clamp01((nx - 0.48) / 0.42) * 0.24;
    return clamp01(edge * (0.16 + 0.84 * editorialClear + rightBoost));
  }

  /* Multi-mode mathematical field evaluation */
  function evaluateCell(nx, ny, time, pointer, variant, modeKey = "signal", pulse = null) {
    const aspect = variant === "banner" ? 2.4 : variant === "stage" ? 1.85 : 1.62;
    const x = (nx - 0.5) * aspect;
    const y = ny - 0.5;

    let base = 0;
    let ridge = 0;
    let phaseOffset = 0;

    if (modeKey === "plate") {
      /* Serene architectural horizon swells & clean stratified bands */
      const wx = x + 0.18 * Math.sin(y * 2.4 + time * 0.42);
      const wy = y + 0.16 * Math.cos(x * 1.9 - time * 0.36);
      const w1 = Math.sin(wy * 6.8 + Math.sin(wx * 2.2 + time * 0.48) * 1.4 - time * 0.55);
      const w2 = Math.cos(wx * 3.1 - wy * 2.8 + time * 0.32);
      base = (w1 * 0.58 + w2 * 0.42) * 0.5 + 0.5;
      const bands = (base * 3.4 + time * 0.05) % 1;
      ridge = Math.pow(clamp01(1 - Math.abs(bands * 2 - 1)), 2.8);
      phaseOffset = w2 * 0.14;
    } else if (modeKey === "press") {
      /* Kinetic angular moire & energetic diagonal interference pulses */
      const wx = x + 0.32 * Math.sin((x - y) * 3.6 + time * 0.92);
      const wy = y + 0.26 * Math.cos((x + y) * 3.2 - time * 0.78);
      const w1 = Math.sin((wx * 5.6 - wy * 4.4) + time * 1.05);
      const w2 = Math.cos(Math.hypot(wx * 1.5, wy * 1.4) * 7.2 - time * 1.15);
      const w3 = Math.sin((wx * 2.8 + wy * 6.2) - time * 0.72);
      base = (w1 * 0.38 + w2 * 0.36 + w3 * 0.26) * 0.5 + 0.5;
      const bands = (base * 5.2 + time * 0.14) % 1;
      ridge = Math.pow(clamp01(1 - Math.abs(bands * 2 - 1)), 2.5);
      phaseOffset = w1 * 0.18;
    } else if (modeKey === "atelier") {
      /* Silk caustic ribbons with dual vortex swirl */
      const r1 = Math.hypot(x + 0.32, y - 0.06);
      const r2 = Math.hypot(x - 0.34, y + 0.10);
      const a1 = Math.atan2(y - 0.06, x + 0.32);
      const a2 = Math.atan2(y + 0.10, x - 0.34);
      const w1 = Math.sin(r1 * 6.2 - a1 * 2.0 - time * 0.78);
      const w2 = Math.cos(r2 * 5.6 + a2 * 2.0 + time * 0.64);
      const w3 = Math.sin((x * 2.6 + y * 3.4) + Math.cos(y * 4.0 - time * 0.5));
      base = (w1 * 0.40 + w2 * 0.38 + w3 * 0.22) * 0.5 + 0.5;
      const bands = (base * 4.4 + time * 0.09) % 1;
      ridge = Math.pow(clamp01(1 - Math.abs(bands * 2 - 1)), 3.0);
      phaseOffset = (w1 - w2) * 0.12;
    } else {
      /* Signal (default): Domain-warped trigonometric interference + sharp topographic contour ridges */
      const wx = x + 0.30 * Math.sin(y * 3.2 + time * 0.58) + 0.15 * Math.cos((x + y) * 2.5 - time * 0.38);
      const wy = y + 0.26 * Math.cos(x * 2.9 - time * 0.50) + 0.13 * Math.sin((x - y) * 2.7 + time * 0.44);
      const w1 = Math.sin(wx * 4.6 + wy * 2.3 + time * 0.74);
      const w2 = Math.cos(wx * 2.8 - wy * 5.2 - time * 0.56);
      const w3 = Math.sin(Math.hypot(wx * 1.45, wy * 1.65) * 5.8 - time * 0.88);
      base = (w1 * 0.40 + w2 * 0.34 + w3 * 0.26) * 0.5 + 0.5;
      const bands = (base * 4.6 + time * 0.09) % 1;
      ridge = Math.pow(clamp01(1 - Math.abs(bands * 2 - 1)), 2.6);
      phaseOffset = w1 * 0.14;
    }

    /* Pointer magnetic ripple */
    let ripple = 0;
    if (pointer && pointer.active > 0.01) {
      const pdx = (nx - pointer.x) * aspect;
      const pdy = ny - pointer.y;
      const pdist = Math.hypot(pdx, pdy);
      if (pdist < 0.46) {
        const falloff = 1 - pdist / 0.46;
        ripple = falloff * falloff * (0.55 + 0.45 * Math.sin(pdist * 28 - time * 4.2)) * pointer.active * 0.62;
      }
    }

    /* Optional click / mode-switch shockwave ring */
    let waveRing = 0;
    if (pulse && pulse.strength > 0.01) {
      const cdx = (nx - pulse.x) * aspect;
      const cdy = ny - pulse.y;
      const cdist = Math.hypot(cdx, cdy);
      const ringDist = Math.abs(cdist - pulse.radius);
      if (ringDist < 0.14) {
        waveRing = (1 - ringDist / 0.14) * pulse.strength * 0.7;
      }
    }

    const mask = computeLegibilityMask(nx, ny, variant);
    const rawEnergy = clamp01(base * 0.52 + ridge * 0.48 + ripple + waveRing);
    const energy = clamp01(rawEnergy * mask + ripple * 0.36 + waveRing * 0.45);
    const phase = clamp01(nx * 0.62 + (1 - ny) * 0.26 + phaseOffset + 0.12);
    return { energy, phase, ridge, mask };
  }

  function pickGlyph(energy, modeKey = "signal") {
    const ramp = getMode(modeKey).ramp;
    const idx = Math.min(ramp.length - 1, Math.max(0, Math.floor(clamp01(energy) * (ramp.length - 0.001))));
    return ramp[idx];
  }

  function pickColor(phase, isDark, energy, modeKey = "signal") {
    const mode = getMode(modeKey);
    const stops = isDark ? mode.darkStops : mode.lightStops;
    const scaled = clamp01(phase) * (stops.length - 1);
    const i = Math.min(stops.length - 2, Math.floor(scaled));
    const f = scaled - i;
    const a = stops[i];
    const b = stops[i + 1];
    const r = Math.round(a[0] + (b[0] - a[0]) * f);
    const g = Math.round(a[1] + (b[1] - a[1]) * f);
    const bl = Math.round(a[2] + (b[2] - a[2]) * f);
    const alpha = isDark
      ? (0.20 + energy * 0.66).toFixed(3)
      : (0.16 + energy * 0.58).toFixed(3);
    return `rgba(${r},${g},${bl},${alpha})`;
  }

  /* Export pure functions for deterministic unit tests */
  if (typeof globalThis !== "undefined") {
    globalThis.CutlineAsciiMath = {
      RAMP,
      MODES,
      computeLegibilityMask,
      evaluateCell,
      pickGlyph,
      pickColor,
    };
  }

  if (typeof window === "undefined" || typeof document === "undefined") {
    return;
  }

  const instances = [];

  const mountShader = (canvas) => {
    const ctx = canvas.getContext("2d", { alpha: true });
    if (!ctx) return;

    const variant = canvas.dataset.asciiVariant || "hero";
    const reducedQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    let reduced = reducedQuery.matches;
    let modeKey = canvas.dataset.asciiMode || "signal";
    let width = 0;
    let height = 0;
    let cols = 0;
    let rows = 0;
    let cellW = 14;
    let cellH = 20;
    let fontSize = 13;
    let visible = true;
    let rafId = 0;
    let lastDraw = 0;
    let startTime = performance.now();
    let frameCount = 0;

    const pointer = { x: 0.68, y: 0.42, tx: 0.68, ty: 0.42, active: 0, targetActive: 0 };
    const pulse = { x: 0.62, y: 0.45, radius: 0, strength: 0 };

    const measure = () => {
      const host = canvas.parentElement;
      if (!host) return;
      const rect = host.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = Math.max(1, Math.floor(rect.width));
      height = Math.max(1, Math.floor(rect.height));
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const compact = width < 720;
      fontSize = compact ? 11 : variant === "stage" ? 12 : variant === "banner" ? 12 : 13;
      cellW = compact ? 14 : variant === "stage" ? 16 : variant === "banner" ? 14 : 14;
      cellH = compact ? 18 : variant === "stage" ? 16 : variant === "banner" ? 18 : 20;
      cols = Math.ceil(width / cellW) + 1;
      rows = Math.ceil(height / cellH) + 1;
      ctx.font = `500 ${fontSize}px "IBM Plex Mono", ui-monospace, monospace`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
    };

    const drawAtmosphereRibbons = (t, isDark) => {
      if (variant !== "hero" && variant !== "stage") return;
      const mode = getMode(modeKey);
      const colors = isDark || variant === "stage" ? mode.glowDark : mode.glowLight;
      const pools = variant === "stage"
        ? [
            {
              cx: width * (0.14 + Math.sin(t * 0.28) * 0.06),
              cy: height * (0.58 + Math.cos(t * 0.24) * 0.08),
              r: Math.max(width, height) * 0.48,
              color: colors[0].replace(/[\d.]+\)$/, "0.42)"),
            },
            {
              cx: width * (0.86 + Math.cos(t * 0.25) * 0.06),
              cy: height * (0.52 + Math.sin(t * 0.29) * 0.08),
              r: Math.max(width, height) * 0.48,
              color: colors[2].replace(/[\d.]+\)$/, "0.36)"),
            },
            {
              cx: width * (0.50 + Math.sin(t * 0.22 + 1.1) * 0.09),
              cy: height * (0.94 + Math.cos(t * 0.21) * 0.04),
              r: Math.max(width, height) * 0.56,
              color: colors[1].replace(/[\d.]+\)$/, "0.34)"),
            },
          ]
        : [
            {
              cx: width * (0.74 + Math.sin(t * 0.34) * 0.08),
              cy: height * (0.34 + Math.cos(t * 0.28) * 0.08),
              r: Math.max(width, height) * 0.46,
              color: colors[0],
            },
            {
              cx: width * (0.58 + Math.cos(t * 0.26) * 0.09),
              cy: height * (0.76 + Math.sin(t * 0.31) * 0.06),
              r: Math.max(width, height) * 0.40,
              color: colors[1],
            },
            {
              cx: width * (0.18 + Math.sin(t * 0.22 + 1.4) * 0.06),
              cy: height * (0.82 + Math.cos(t * 0.25) * 0.06),
              r: Math.max(width, height) * 0.36,
              color: colors[2],
            },
          ];

      for (const pool of pools) {
        const grad = ctx.createRadialGradient(pool.cx, pool.cy, 0, pool.cx, pool.cy, pool.r);
        grad.addColorStop(0, pool.color);
        grad.addColorStop(0.55, pool.color.replace(/[\d.]+\)$/, (m) => `${(parseFloat(m) * 0.38).toFixed(3)})`));
        grad.addColorStop(1, "rgba(0,0,0,0)");
        ctx.fillStyle = grad;
        ctx.fillRect(0, 0, width, height);
      }

      if (pointer.active > 0.02) {
        const px = pointer.x * width;
        const py = pointer.y * height;
        const pr = Math.min(width, height) * 0.34;
        const pGrad = ctx.createRadialGradient(px, py, 0, px, py, pr);
        const halo = isDark || variant === "stage"
          ? `rgba(140, 212, 255, ${(0.24 * pointer.active).toFixed(3)})`
          : `rgba(116, 178, 245, ${(0.22 * pointer.active).toFixed(3)})`;
        pGrad.addColorStop(0, halo);
        pGrad.addColorStop(1, "rgba(0,0,0,0)");
        ctx.fillStyle = pGrad;
        ctx.fillRect(0, 0, width, height);
      }
    };

    const drawFrame = (now) => {
      if (!width || !height) return;
      const isDark = variant === "stage" ? true : document.documentElement.classList.contains("dark");
      const scrollPhase = Number.parseFloat(canvas.dataset.scrollPhase || "0") || 0;
      const elapsed = reduced ? 1.85 : (now - startTime) * 0.001;
      const t = elapsed * 0.76 + scrollPhase;

      /* Smooth pointer & shockwave physics */
      pointer.x += (pointer.tx - pointer.x) * 0.10;
      pointer.y += (pointer.ty - pointer.y) * 0.10;
      pointer.active += (pointer.targetActive - pointer.active) * 0.08;

      if (pulse.strength > 0.005) {
        pulse.radius += 0.032;
        pulse.strength *= 0.92;
      } else {
        pulse.strength = 0;
      }

      ctx.clearRect(0, 0, width, height);
      drawAtmosphereRibbons(t, isDark);

      ctx.font = `500 ${fontSize}px "IBM Plex Mono", ui-monospace, monospace`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";

      const invCols = cols > 1 ? 1 / (cols - 1) : 1;
      const invRows = rows > 1 ? 1 / (rows - 1) : 1;

      for (let r = 0; r < rows; r += 1) {
        const ny = r * invRows;
        const py = r * cellH + cellH * 0.5;
        for (let c = 0; c < cols; c += 1) {
          const nx = c * invCols;
          const { energy, phase } = evaluateCell(nx, ny, t, pointer, variant, modeKey, pulse);
          if (energy < 0.075) continue;
          const px = c * cellW + cellW * 0.5;
          if (variant === "stage" && energy < 0.44) {
            /* Crisp halftone dot matrix in low-to-mid energy bands on obsidian stage */
            ctx.fillStyle = pickColor(phase, true, energy * 0.92, modeKey);
            const dotR = 1.15 + energy * 1.6;
            ctx.beginPath();
            ctx.arc(px, py, dotR, 0, Math.PI * 2);
            ctx.fill();
            continue;
          }
          const glyph = pickGlyph(energy, modeKey);
          if (glyph === " ") continue;
          ctx.fillStyle = pickColor(phase, isDark, energy, modeKey);
          ctx.fillText(glyph, px, py);
        }
      }

      frameCount += 1;
      canvas.dataset.asciiReady = "true";
      canvas.dataset.asciiMode = modeKey;
      canvas.dataset.asciiFrames = String(frameCount);
    };

    const tick = (now) => {
      rafId = 0;
      if (!visible || reduced) return;
      if (now - lastDraw >= 33) {
        lastDraw = now;
        drawFrame(now);
      }
      rafId = requestAnimationFrame(tick);
    };

    const start = () => {
      if (reduced) {
        drawFrame(performance.now());
        return;
      }
      if (!rafId && visible) {
        lastDraw = 0;
        rafId = requestAnimationFrame(tick);
      }
    };

    const stop = () => {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
    };

    const triggerPulse = (nx = 0.62, ny = 0.45) => {
      pulse.x = clamp01(nx);
      pulse.y = clamp01(ny);
      pulse.radius = 0.02;
      pulse.strength = 1.0;
      if (reduced) drawFrame(performance.now());
    };

    const setMode = (nextMode) => {
      if (!MODES[nextMode]) return;
      modeKey = nextMode;
      canvas.dataset.asciiMode = nextMode;
      triggerPulse(0.58, 0.44);
      drawFrame(performance.now());
    };

    const host = canvas.parentElement;
    if (host) {
      host.addEventListener("pointermove", (event) => {
        if (reduced) return;
        const rect = host.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        pointer.tx = clamp01((event.clientX - rect.left) / rect.width);
        pointer.ty = clamp01((event.clientY - rect.top) / rect.height);
        pointer.targetActive = 1;
      }, { passive: true });
      host.addEventListener("pointerleave", () => {
        pointer.targetActive = 0;
      }, { passive: true });
      host.addEventListener("pointerdown", (event) => {
        if (reduced) return;
        if (event.target && event.target.closest && event.target.closest("button, a, input, select")) return;
        const rect = host.getBoundingClientRect();
        if (!rect.width || !rect.height) return;
        triggerPulse((event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height);
      }, { passive: true });
    }

    if ("IntersectionObserver" in window) {
      const io = new IntersectionObserver((entries) => {
        const entry = entries[0];
        visible = Boolean(entry?.isIntersecting);
        if (visible) start();
        else stop();
      }, { threshold: 0.01 });
      io.observe(canvas);
    }

    if ("ResizeObserver" in window && host) {
      const ro = new ResizeObserver(() => {
        measure();
        drawFrame(performance.now());
      });
      ro.observe(host);
    } else {
      window.addEventListener("resize", () => {
        measure();
        drawFrame(performance.now());
      }, { passive: true });
    }

    const themeObserver = new MutationObserver(() => {
      drawFrame(performance.now());
    });
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });

    reducedQuery.addEventListener?.("change", (event) => {
      reduced = event.matches;
      if (reduced) {
        stop();
        drawFrame(performance.now());
      } else {
        startTime = performance.now();
        start();
      }
    });

    measure();
    drawFrame(performance.now());
    start();

    instances.push({ canvas, variant, setMode, triggerPulse });
  };

  window.CutlineAscii = {
    setMode(modeKey) {
      instances.forEach((inst) => inst.setMode(modeKey));
    },
    pulse(nx, ny) {
      instances.forEach((inst) => inst.triggerPulse(nx, ny));
    },
  };

  const boot = () => {
    document.querySelectorAll("canvas[data-ascii-shader]").forEach(mountShader);
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot, { once: true });
  } else {
    boot();
  }
})();
