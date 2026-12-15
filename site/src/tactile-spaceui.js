/*
 * Cutline × Space UI native tactile craft engine.
 * - Procedural Web Audio API micro-SFX synthesizer (zero audio file fetches)
 * - Floating bottom utility dock (Theme, Sound toggle, CLI pref, Saved Favorites)
 * - Interactive Shader Orb canvas (pointer tilt, click pulse, direction palettes)
 * - Interactive Motion Timeline scrubber (4 landmarks + reduced-motion preview)
 */
(() => {
  const SOUND_KEY = "cutline-sound";
  const CLI_KEY = "cutline-cli";
  const FAV_KEY = "cutline-favorites";

  const CLI_CLIENTS = [
    { key: "claude", label: "Claude Code", short: "claude" },
    { key: "codex", label: "Codex", short: "codex" },
    { key: "json", label: "MCP JSON", short: "json" },
    { key: "cli", label: "Try CLI", short: "uv" },
  ];

  const SOUND_PRESETS = {
    tick: { type: "sine", f0: 680, f1: 520, dur: 0.028, gain: 0.028 },
    click: { type: "triangle", f0: 520, f1: 300, dur: 0.042, gain: 0.045 },
    pop: { type: "sine", f0: 420, f1: 760, dur: 0.068, gain: 0.048 },
    chime: { type: "sine", f0: 587.33, f1: 880, dur: 0.11, gain: 0.042 },
    orb: { type: "sine", f0: 330, f1: 495, dur: 0.16, gain: 0.05 },
  };

  const ORB_PALETTES = {
    signal: {
      name: "Precise",
      role: "Boundary trace · #46A5D8",
      c1: [70, 165, 216],
      c2: [185, 206, 248],
      c3: [127, 181, 179],
      core: [223, 241, 252],
      hex: ["#101414", "#46A5D8", "#B9CEF8", "#7FB5B3"],
    },
    plate: {
      name: "Considered",
      role: "Instrument scale · #5C7CE6",
      c1: [92, 124, 230],
      c2: [218, 167, 210],
      c3: [185, 206, 248],
      core: [240, 244, 255],
      hex: ["#F7F8FA", "#5C7CE6", "#DAA7D2", "#B9CEF8"],
    },
    press: {
      name: "Energetic",
      role: "Physical rhythm · #E06D4A",
      c1: [224, 109, 74],
      c2: [232, 162, 118],
      c3: [218, 167, 210],
      core: [255, 238, 224],
      hex: ["#FAF7F4", "#E06D4A", "#E8A276", "#DAA7D2"],
    },
    atelier: {
      name: "Atelier",
      role: "Editorial calm · #4D998F",
      c1: [77, 153, 143],
      c2: [182, 241, 233],
      c3: [143, 174, 232],
      core: [236, 252, 249],
      hex: ["#F6F8F7", "#4D998F", "#B6F1E9", "#8FAEE8"],
    },
  };

  const TIMELINE_LANDMARKS = [
    { ms: 0, label: "Idle", desc: "Initial boundary visible before first request", ease: "static", travelPx: 0 },
    { ms: 180, label: "Rise", desc: "Requests advance smoothly via transform-only glide", ease: "cubic-bezier(0.16, 1, 0.3, 1)", travelPx: 28 },
    { ms: 720, label: "Boundary", desc: "Cap threshold locks; marker snaps with zero CLS", ease: "cubic-bezier(0.22, 1, 0.36, 1)", travelPx: 76 },
    { ms: 1260, label: "Settled", desc: "Final state readable without JS or active animation", ease: "settled", travelPx: 100 },
  ];

  function toggleFavorite(list, item) {
    if (!item || !item.id) return Array.isArray(list) ? [...list] : [];
    const current = Array.isArray(list) ? list : [];
    const exists = current.some((entry) => entry.id === item.id);
    if (exists) return current.filter((entry) => entry.id !== item.id);
    return [
      {
        id: String(item.id),
        title: String(item.title || item.id),
        href: String(item.href || ""),
        meta: String(item.meta || ""),
      },
      ...current.slice(0, 23),
    ];
  }

  function removeFavorite(list, id) {
    return (Array.isArray(list) ? list : []).filter((entry) => entry.id !== id);
  }

  function cycleClient(currentKey) {
    const idx = CLI_CLIENTS.findIndex((c) => c.key === currentKey);
    return CLI_CLIENTS[(idx + 1) % CLI_CLIENTS.length];
  }

  function evaluateTimeline(ms, reducedMotion) {
    const clamped = Math.max(0, Math.min(1260, Number(ms) || 0));
    let active = TIMELINE_LANDMARKS[0];
    for (const lm of TIMELINE_LANDMARKS) {
      if (clamped >= lm.ms) active = lm;
    }
    const progress = clamped / 1260;
    const visualPct = reducedMotion ? (clamped >= 180 ? 100 : 0) : Math.round(progress * 100);
    return {
      ms: Math.round(clamped),
      progress,
      visualPct,
      landmark: active,
      reducedMode: reducedMotion ? "instant-opacity" : "compositor-transform",
    };
  }

  /* Export pure logic for deterministic Node unit tests */
  if (typeof globalThis !== "undefined") {
    globalThis.CutlineTactileLogic = {
      CLI_CLIENTS,
      SOUND_PRESETS,
      ORB_PALETTES,
      TIMELINE_LANDMARKS,
      toggleFavorite,
      removeFavorite,
      cycleClient,
      evaluateTimeline,
    };
  }

  if (typeof window === "undefined" || typeof document === "undefined") {
    return;
  }

  /* Storage helpers ------------------------------------------------------ */
  const readJson = (key, fallback) => {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  };
  const writeJson = (key, value) => {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* private mode */
    }
  };
  const readStr = (key, fallback) => {
    try {
      return localStorage.getItem(key) ?? fallback;
    } catch {
      return fallback;
    }
  };
  const writeStr = (key, value) => {
    try {
      localStorage.setItem(key, value);
    } catch {
      /* private mode */
    }
  };

  /* 1. Procedural Web Audio Sound Engine --------------------------------- */
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const storedSound = readStr(SOUND_KEY, "");
  let soundEnabled = storedSound ? storedSound === "on" : !reducedMotion;
  let audioCtx = null;

  const ensureAudio = () => {
    if (!audioCtx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return null;
      audioCtx = new Ctx();
    }
    if (audioCtx.state === "suspended") {
      audioCtx.resume().catch(() => {});
    }
    return audioCtx;
  };

  const playSound = (name) => {
    if (!soundEnabled) return;
    const preset = SOUND_PRESETS[name] || SOUND_PRESETS.click;
    const ctx = ensureAudio();
    if (!ctx) return;
    try {
      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      const filter = ctx.createBiquadFilter();
      filter.type = "lowpass";
      filter.frequency.setValueAtTime(2200, now);

      osc.type = preset.type;
      osc.frequency.setValueAtTime(preset.f0, now);
      osc.frequency.exponentialRampToValueAtTime(Math.max(40, preset.f1), now + preset.dur);

      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.linearRampToValueAtTime(preset.gain, now + 0.006);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + preset.dur);

      osc.connect(filter);
      filter.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + preset.dur + 0.015);
    } catch {
      /* ignore blocked autoplay before gesture */
    }
  };

  window.CutlineAudio = {
    isEnabled: () => soundEnabled,
    setEnabled: (next) => {
      soundEnabled = Boolean(next);
      writeStr(SOUND_KEY, soundEnabled ? "on" : "off");
      if (soundEnabled) playSound("chime");
    },
    play: playSound,
  };

  /* Global subtle tactile click sound on tabs, copy, and buttons */
  document.addEventListener("click", (event) => {
    const target = event.target?.closest?.("button, a.button, [role='tab']");
    if (!target) return;
    if (target.matches("[data-dock-sound]")) return;
    if (target.matches("[data-copy-target]")) {
      playSound("chime");
    } else if (target.matches("[data-favorite-toggle]")) {
      playSound("pop");
    } else if (target.matches("[role='tab'], [data-study-toggle], [data-orb-palette-btn], [data-timeline-step]")) {
      playSound("tick");
    } else {
      playSound("click");
    }
  }, { passive: true });

  /* 2. Floating Bottom Utility Dock & Saved Favorites -------------------- */
  const initDock = () => {
    const dock = document.getElementById("space-dock");
    if (!dock) return;

    const rootPrefix = dock.dataset.rootPrefix || "";
    const themeBtn = dock.querySelector("[data-dock-theme]");
    const soundBtn = dock.querySelector("[data-dock-sound]");
    const soundLabel = dock.querySelector("[data-dock-sound-label]");
    const cliBtn = dock.querySelector("[data-dock-cli]");
    const cliLabel = dock.querySelector("[data-dock-cli-label]");
    const favBtn = dock.querySelector("[data-dock-fav-trigger]");
    const favCount = dock.querySelector("[data-dock-fav-count]");
    const favPopover = document.getElementById("dock-fav-popover");
    const favListEl = favPopover?.querySelector("[data-dock-fav-list]");
    const favEmptyEl = favPopover?.querySelector("[data-dock-fav-empty]");
    const favClearBtn = favPopover?.querySelector("[data-dock-fav-clear]");

    /* Sync Theme Button */
    const syncThemeBtn = () => {
      const isDark = document.documentElement.classList.contains("dark");
      if (themeBtn) {
        themeBtn.setAttribute("aria-pressed", String(isDark));
        themeBtn.setAttribute("aria-label", isDark ? "Switch to light theme" : "Switch to dark theme");
      }
    };
    themeBtn?.addEventListener("click", () => {
      const topToggle = document.getElementById("theme-toggle");
      if (topToggle) topToggle.click();
      else document.documentElement.classList.toggle("dark");
      syncThemeBtn();
    });
    new MutationObserver(syncThemeBtn).observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });
    syncThemeBtn();

    /* Sync Sound Button */
    const syncSoundBtn = () => {
      if (!soundBtn) return;
      soundBtn.setAttribute("aria-pressed", String(soundEnabled));
      soundBtn.setAttribute("aria-label", soundEnabled ? "Mute UI sounds" : "Enable UI sounds");
      if (soundLabel) soundLabel.textContent = soundEnabled ? "Sound on" : "Muted";
    };
    soundBtn?.addEventListener("click", () => {
      window.CutlineAudio.setEnabled(!soundEnabled);
      syncSoundBtn();
    });
    syncSoundBtn();

    /* Sync CLI Preference Button */
    let currentCli = readStr(CLI_KEY, "claude");
    if (!CLI_CLIENTS.some((c) => c.key === currentCli)) currentCli = "claude";
    const syncCli = (activateTab) => {
      const meta = CLI_CLIENTS.find((c) => c.key === currentCli) || CLI_CLIENTS[0];
      if (cliLabel) cliLabel.textContent = meta.short;
      if (cliBtn) cliBtn.setAttribute("aria-label", `Preferred client: ${meta.label} (click to switch)`);
      if (activateTab) {
        const tab = document.getElementById(`install-tab-${meta.key}`);
        if (tab && tab.getAttribute("aria-selected") !== "true") tab.click();
      }
    };
    cliBtn?.addEventListener("click", () => {
      const next = cycleClient(currentCli);
      currentCli = next.key;
      writeStr(CLI_KEY, currentCli);
      syncCli(true);
    });
    document.querySelectorAll("[id^='install-tab-']").forEach((tab) => {
      tab.addEventListener("click", () => {
        const key = tab.id.replace("install-tab-", "");
        if (CLI_CLIENTS.some((c) => c.key === key)) {
          currentCli = key;
          writeStr(CLI_KEY, currentCli);
          syncCli(false);
        }
      });
    });
    syncCli(true);

    /* Sync Saved Favorites */
    let favorites = readJson(FAV_KEY, []);
    if (!Array.isArray(favorites)) favorites = [];

    const renderFavorites = () => {
      if (favCount) favCount.textContent = String(favorites.length);
      if (favBtn) {
        favBtn.setAttribute("aria-label", `Saved studies (${favorites.length})`);
      }
      document.querySelectorAll("[data-favorite-toggle]").forEach((btn) => {
        const id = btn.dataset.favId || "";
        const saved = favorites.some((f) => f.id === id);
        btn.setAttribute("aria-pressed", String(saved));
        btn.setAttribute("aria-label", saved ? `Remove ${btn.dataset.favTitle || id} from favorites` : `Save ${btn.dataset.favTitle || id} to favorites`);
        const label = btn.querySelector("[data-fav-label]");
        if (label) label.textContent = saved ? "Saved" : "Save";
      });

      if (favListEl && favEmptyEl) {
        favListEl.innerHTML = "";
        const hasItems = favorites.length > 0;
        favEmptyEl.hidden = hasItems;
        if (favClearBtn) favClearBtn.hidden = !hasItems;
        for (const item of favorites) {
          const li = document.createElement("li");
          li.className = "dock-fav-row";
          const link = document.createElement("a");
          link.className = "dock-fav-link";
          link.href = `${rootPrefix}${item.href}`;
          const title = document.createElement("strong");
          title.textContent = item.title;
          const meta = document.createElement("span");
          meta.textContent = item.meta || "Saved study";
          link.append(title, meta);

          const removeBtn = document.createElement("button");
          removeBtn.type = "button";
          removeBtn.className = "dock-fav-remove";
          removeBtn.setAttribute("aria-label", `Remove ${item.title}`);
          removeBtn.textContent = "×";
          removeBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            favorites = removeFavorite(favorites, item.id);
            writeJson(FAV_KEY, favorites);
            playSound("tick");
            renderFavorites();
          });

          li.append(link, removeBtn);
          favListEl.appendChild(li);
        }
      }
    };

    document.querySelectorAll("[data-favorite-toggle]").forEach((btn) => {
      btn.addEventListener("click", (event) => {
        event.preventDefault();
        event.stopPropagation();
        favorites = toggleFavorite(favorites, {
          id: btn.dataset.favId,
          title: btn.dataset.favTitle,
          href: btn.dataset.favPath,
          meta: btn.dataset.favMeta,
        });
        writeJson(FAV_KEY, favorites);
        renderFavorites();
      });
    });

    const closePopover = () => {
      if (!favPopover || !favBtn) return;
      favPopover.hidden = true;
      favBtn.setAttribute("aria-expanded", "false");
    };
    const togglePopover = () => {
      if (!favPopover || !favBtn) return;
      const nextOpen = favPopover.hidden;
      favPopover.hidden = !nextOpen;
      favBtn.setAttribute("aria-expanded", String(nextOpen));
      if (nextOpen) window.CutlineMotion?.animatePanel(favPopover);
    };
    favBtn?.addEventListener("click", (e) => {
      e.stopPropagation();
      togglePopover();
    });
    favClearBtn?.addEventListener("click", () => {
      favorites = [];
      writeJson(FAV_KEY, favorites);
      playSound("tick");
      renderFavorites();
    });
    document.addEventListener("click", (e) => {
      if (favPopover && !favPopover.hidden && !dock.contains(e.target)) closePopover();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && favPopover && !favPopover.hidden) {
        closePopover();
        favBtn?.focus();
      }
    });

    renderFavorites();
    dock.dataset.dockReady = "true";
  };

  /* 3. Interactive Shader Orb Micro-Demo --------------------------------- */
  const initShaderOrb = () => {
    const stage = document.querySelector("[data-orb-demo]");
    const canvas = stage?.querySelector("canvas[data-shader-orb]");
    if (!stage || !canvas) return;
    const ctx = canvas.getContext("2d", { alpha: true });
    if (!ctx) return;

    let activeKey = "signal";
    let palette = ORB_PALETTES[activeKey];
    let pulse = 0;
    let tiltX = 0;
    let tiltY = 0;
    let targetX = 0;
    let targetY = 0;
    let visible = true;
    let rafId = 0;
    let lastDraw = 0;
    let size = 200;

    const paletteButtons = Array.from(stage.querySelectorAll("[data-orb-palette-btn]"));
    const roleLabel = stage.querySelector("[data-orb-role]");
    const swatchStrip = stage.querySelector("[data-orb-swatches]");

    const syncPaletteUI = () => {
      palette = ORB_PALETTES[activeKey] || ORB_PALETTES.signal;
      canvas.dataset.orbPalette = activeKey;
      paletteButtons.forEach((btn) => {
        btn.setAttribute("aria-pressed", String(btn.dataset.orbPaletteBtn === activeKey));
      });
      if (roleLabel) roleLabel.textContent = `${palette.name} · ${palette.role}`;
      if (swatchStrip) {
        swatchStrip.innerHTML = "";
        palette.hex.forEach((hex) => {
          const dot = document.createElement("i");
          dot.style.background = hex;
          dot.title = hex;
          swatchStrip.appendChild(dot);
        });
      }
    };

    const measure = () => {
      const rect = canvas.getBoundingClientRect();
      size = Math.max(140, Math.floor(Math.min(rect.width || 200, rect.height || 200)));
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(size * dpr);
      canvas.height = Math.floor(size * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const draw = (now) => {
      const t = reducedMotion ? 1.4 : now * 0.0012;
      const isDark = document.documentElement.classList.contains("dark");
      tiltX += (targetX - tiltX) * 0.1;
      tiltY += (targetY - tiltY) * 0.1;
      pulse *= 0.91;

      const cx = size * 0.5;
      const cy = size * 0.5;
      const r = size * (0.37 + pulse * 0.035);

      ctx.clearRect(0, 0, size, size);

      /* Outer soft prism halo */
      const halo = ctx.createRadialGradient(cx, cy, r * 0.45, cx, cy, size * 0.49);
      halo.addColorStop(0, `rgba(${palette.c1.join(",")},${isDark ? 0.36 : 0.24})`);
      halo.addColorStop(0.6, `rgba(${palette.c2.join(",")},${isDark ? 0.2 : 0.16})`);
      halo.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(cx, cy, size * 0.49, 0, Math.PI * 2);
      ctx.fill();

      /* Expanding click resonance ring */
      if (pulse > 0.03) {
        ctx.save();
        ctx.strokeStyle = `rgba(${palette.c1.join(",")},${(pulse * 0.7).toFixed(3)})`;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(cx, cy, r + (1 - pulse) * size * 0.14, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
      }

      /* Clipped liquid shader orb sphere */
      ctx.save();
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.clip();

      const baseGrad = ctx.createRadialGradient(
        cx - r * 0.28 + tiltX * r * 0.25,
        cy - r * 0.28 + tiltY * r * 0.25,
        r * 0.08,
        cx,
        cy,
        r * 1.15
      );
      baseGrad.addColorStop(0, `rgb(${palette.core.join(",")})`);
      baseGrad.addColorStop(0.45, `rgb(${palette.c2.join(",")})`);
      baseGrad.addColorStop(0.85, `rgb(${palette.c1.join(",")})`);
      baseGrad.addColorStop(1, isDark ? "rgb(20,18,28)" : `rgb(${palette.c3.join(",")})`);
      ctx.fillStyle = baseGrad;
      ctx.fillRect(0, 0, size, size);

      /* Orbiting chromatic shader lobes */
      const lobes = [
        { ax: Math.cos(t * 1.1) * r * 0.34, ay: Math.sin(t * 0.9) * r * 0.32, col: palette.c1, rad: r * 0.78 },
        { ax: Math.sin(t * 0.8 + 1.8) * r * 0.38, ay: Math.cos(t * 1.2) * r * 0.28, col: palette.c3, rad: r * 0.72 },
        { ax: Math.cos(-t * 0.9 + 3.2) * r * 0.28, ay: Math.sin(-t * 1.1) * r * 0.36, col: palette.c2, rad: r * 0.68 },
      ];
      ctx.globalCompositeOperation = isDark ? "screen" : "multiply";
      for (const lobe of lobes) {
        const gx = cx + lobe.ax + tiltX * r * 0.22;
        const gy = cy + lobe.ay + tiltY * r * 0.22;
        const g = ctx.createRadialGradient(gx, gy, 0, gx, gy, lobe.rad);
        g.addColorStop(0, `rgba(${lobe.col.join(",")},${isDark ? 0.72 : 0.42})`);
        g.addColorStop(1, `rgba(${lobe.col.join(",")},0)`);
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(gx, gy, lobe.rad, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalCompositeOperation = "source-over";

      /* Precision ASCII/contour meridian lines etched lightly inside orb */
      ctx.strokeStyle = isDark ? "rgba(255,255,255,0.2)" : "rgba(26,23,24,0.12)";
      ctx.lineWidth = 1;
      for (let i = -2; i <= 2; i += 1) {
        const yOff = i * r * 0.28 + Math.sin(t + i) * 3;
        ctx.beginPath();
        ctx.ellipse(cx + tiltX * 6, cy + yOff, r * 0.95, r * 0.24, 0, 0, Math.PI * 2);
        ctx.stroke();
      }

      /* Specular glass rim */
      const spec = ctx.createRadialGradient(
        cx - r * 0.35 + tiltX * 10,
        cy - r * 0.35 + tiltY * 10,
        2,
        cx - r * 0.25,
        cy - r * 0.25,
        r * 0.65
      );
      spec.addColorStop(0, "rgba(255,255,255,0.78)");
      spec.addColorStop(0.4, "rgba(255,255,255,0.16)");
      spec.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = spec;
      ctx.fillRect(0, 0, size, size);
      ctx.restore();

      /* Crisp perimeter hairline */
      ctx.strokeStyle = isDark ? "rgba(185,206,248,0.34)" : "rgba(185,206,248,0.85)";
      ctx.lineWidth = 1.25;
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.stroke();

      canvas.dataset.orbReady = "true";
    };

    const tick = (now) => {
      rafId = 0;
      if (!visible) return;
      if (reducedMotion && pulse < 0.02) return;
      if (now - lastDraw >= 33) {
        lastDraw = now;
        draw(now);
      }
      rafId = requestAnimationFrame(tick);
    };

    const kick = () => {
      if (!rafId && visible) {
        lastDraw = 0;
        rafId = requestAnimationFrame(tick);
      }
    };

    canvas.addEventListener("pointermove", (e) => {
      const rect = canvas.getBoundingClientRect();
      targetX = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
      targetY = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
      if (reducedMotion) draw(performance.now());
    }, { passive: true });
    canvas.addEventListener("pointerleave", () => {
      targetX = 0;
      targetY = 0;
    }, { passive: true });
    canvas.addEventListener("click", () => {
      pulse = 1;
      playSound("orb");
      draw(performance.now());
      kick();
    });

    paletteButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        activeKey = btn.dataset.orbPaletteBtn || "signal";
        pulse = 0.85;
        syncPaletteUI();
        draw(performance.now());
        kick();
        window.CutlineDirection?.apply(activeKey, { fromOrb: true });
      });
    });

    window.addEventListener("cutline:direction", (event) => {
      const nextKey = event.detail?.key;
      if (!nextKey || nextKey === activeKey) return;
      if (!ORB_PALETTES[nextKey]) return;
      activeKey = nextKey;
      pulse = 0.85;
      syncPaletteUI();
      draw(performance.now());
      kick();
    });

    if ("IntersectionObserver" in window) {
      new IntersectionObserver((entries) => {
        visible = Boolean(entries[0]?.isIntersecting);
        if (visible && !reducedMotion) kick();
        else if (!visible && rafId) {
          cancelAnimationFrame(rafId);
          rafId = 0;
        }
      }, { threshold: 0.05 }).observe(canvas);
    }

    new MutationObserver(() => draw(performance.now())).observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });

    measure();
    syncPaletteUI();
    draw(performance.now());
    if (!reducedMotion) kick();
  };

  /* 3b. Hero Direction & Shader Morph Switcher --------------------------- */
  const HERO_DIRECTIONS = {
    signal: { label: "Precise", note: "Topographic prism · #46A5D8" },
    plate: { label: "Considered", note: "Editorial horizon · #546C8E" },
    press: { label: "Energetic", note: "Kinetic moire · #347AE8" },
    atelier: { label: "Atelier", note: "Silk caustics · #AE6CA8" },
  };

  const initHeroDirectionMorph = () => {
    const hero = document.querySelector(".hero[data-hero-direction]");
    const bar = document.querySelector("[data-hero-directions]");
    if (!hero || !bar) return;

    const buttons = Array.from(bar.querySelectorAll("[data-hero-dir-btn]"));
    const readout = bar.querySelector("[data-hero-dir-note]");
    let current = hero.dataset.heroDirection || "signal";

    const apply = (key, opts = {}) => {
      if (!HERO_DIRECTIONS[key]) return;
      current = key;
      hero.dataset.heroDirection = key;
      if (readout) readout.textContent = HERO_DIRECTIONS[key].note;
      buttons.forEach((btn) => {
        btn.setAttribute("aria-pressed", String(btn.dataset.heroDirBtn === key));
      });
      window.CutlineAscii?.setMode(key);
      if (!opts.silent) {
        playSound("orb");
      }
      if (!opts.fromOrb) {
        window.dispatchEvent(new CustomEvent("cutline:direction", { detail: { key } }));
      }
    };

    window.CutlineDirection = { apply, current: () => current };

    buttons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextKey = btn.dataset.heroDirBtn || "signal";
        apply(nextKey);
      });
    });

    apply(current, { silent: true, fromOrb: true });
  };

  /* 4. Interactive Motion Timeline Scrubber ------------------------------ */
  const initTactileTimeline = () => {
    const rootEl = document.querySelector("[data-tactile-timeline]");
    if (!rootEl) return;

    const slider = rootEl.querySelector("[data-timeline-slider]");
    const stepBtns = Array.from(rootEl.querySelectorAll("[data-timeline-step]"));
    const fillBar = rootEl.querySelector("[data-timeline-fill]");
    const needle = rootEl.querySelector("[data-timeline-needle]");
    const msReadout = rootEl.querySelector("[data-timeline-ms]");
    const stateReadout = rootEl.querySelector("[data-timeline-state]");
    const descReadout = rootEl.querySelector("[data-timeline-desc]");
    const easeReadout = rootEl.querySelector("[data-timeline-ease]");
    const reduceToggle = rootEl.querySelector("[data-timeline-reduce]");
    const playBtn = rootEl.querySelector("[data-timeline-play]");

    let currentMs = 720;
    let simReduced = reducedMotion;
    let playing = false;
    let playRaf = 0;
    let playStart = 0;

    const render = () => {
      const state = evaluateTimeline(currentMs, simReduced);
      if (slider) slider.value = String(state.ms);
      if (fillBar) fillBar.style.transform = `scaleX(${state.visualPct / 100})`;
      if (needle) needle.style.transform = `translateX(${state.visualPct}%)`;
      if (msReadout) msReadout.textContent = `${state.ms} ms`;
      if (stateReadout) stateReadout.textContent = state.landmark.label;
      if (descReadout) descReadout.textContent = state.landmark.desc;
      if (easeReadout) easeReadout.textContent = simReduced ? "instant opacity (0 px travel)" : state.landmark.ease;
      if (reduceToggle) reduceToggle.setAttribute("aria-pressed", String(simReduced));

      stepBtns.forEach((btn) => {
        const stepMs = Number(btn.dataset.timelineStep || 0);
        btn.setAttribute("aria-pressed", String(stepMs === state.landmark.ms));
      });
      rootEl.dataset.timelineMs = String(state.ms);
    };

    const stopPlay = () => {
      playing = false;
      if (playRaf) cancelAnimationFrame(playRaf);
      playRaf = 0;
      if (playBtn) {
        playBtn.textContent = "Play";
        playBtn.setAttribute("aria-pressed", "false");
      }
    };

    const startPlay = () => {
      playing = true;
      playStart = performance.now();
      if (playBtn) {
        playBtn.textContent = "Pause";
        playBtn.setAttribute("aria-pressed", "true");
      }
      const step = (now) => {
        if (!playing) return;
        const elapsed = (now - playStart) % 1600;
        currentMs = Math.min(1260, elapsed);
        render();
        playRaf = requestAnimationFrame(step);
      };
      playRaf = requestAnimationFrame(step);
    };

    slider?.addEventListener("input", () => {
      stopPlay();
      currentMs = Number(slider.value || 0);
      render();
    });

    stepBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        stopPlay();
        currentMs = Number(btn.dataset.timelineStep || 0);
        render();
      });
    });

    reduceToggle?.addEventListener("click", () => {
      simReduced = !simReduced;
      render();
    });

    playBtn?.addEventListener("click", () => {
      if (playing) stopPlay();
      else startPlay();
    });

    render();
    rootEl.dataset.timelineReady = "true";
  };

  const boot = () => {
    initDock();
    initHeroDirectionMorph();
    initShaderOrb();
    initTactileTimeline();
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot, { once: true });
  } else {
    boot();
  }
})();
