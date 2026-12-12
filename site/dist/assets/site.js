/* Progressive enhancement for the static Cutline site. */
(() => {
  const root = document.documentElement;

  /* Theme -------------------------------------------------------------- */
  const toggle = document.getElementById("theme-toggle");
  const storageKey = "cutline-theme";
  const read = () => {
    try { return localStorage.getItem(storageKey); } catch { return null; }
  };
  const save = (value) => {
    try { localStorage.setItem(storageKey, value); } catch { /* private mode */ }
  };
  const applyTheme = (dark, persist) => {
    root.classList.toggle("dark", dark);
    if (toggle) {
      toggle.setAttribute("aria-pressed", String(dark));
      toggle.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
    }
    if (persist) save(dark ? "dark" : "light");
  };
  const stored = read();
  if (stored === "dark" || stored === "light") applyTheme(stored === "dark", false);
  else if (matchMedia("(prefers-color-scheme: dark)").matches) applyTheme(true, false);
  toggle?.addEventListener("click", () => applyTheme(!root.classList.contains("dark"), true));

  /* Copy ---------------------------------------------------------------- */
  document.querySelectorAll("[data-copy-target]").forEach((button) => {
    button.addEventListener("click", async () => {
      const target = document.getElementById(button.dataset.copyTarget || "");
      if (!target) return;
      const text = target.textContent || "";
      const original = button.textContent;
      try {
        await navigator.clipboard.writeText(text);
        button.textContent = "Copied";
      } catch {
        const range = document.createRange();
        range.selectNodeContents(target);
        const selection = getSelection();
        selection?.removeAllRanges();
        selection?.addRange(range);
        button.textContent = "Selected";
      }
      setTimeout(() => { button.textContent = original; }, 1800);
    });
  });

  /* Scroll cutline ------------------------------------------------------ */
  const bar = document.getElementById("scroll-progress-bar");
  if (bar) {
    let queued = 0;
    const update = () => {
      queued = 0;
      const max = document.documentElement.scrollHeight - innerHeight;
      const progress = max > 0 ? Math.min(1, Math.max(0, scrollY / max)) : 0;
      bar.style.transform = `scaleX(${progress})`;
    };
    const queue = () => { if (!queued) queued = requestAnimationFrame(update); };
    addEventListener("scroll", queue, { passive: true });
    addEventListener("resize", queue, { passive: true });
    update();
  }

  /* Command bar --------------------------------------------------------- */
  const command = document.getElementById("command");
  const search = document.getElementById("command-search");
  const list = document.getElementById("command-list");
  const empty = document.getElementById("command-empty");
  const summary = command?.querySelector("summary");
  const items = () => Array.from(list?.querySelectorAll("a") ?? []);
  const visible = () => items().filter((link) => !link.closest("li")?.hidden);
  const filter = () => {
    const query = (search?.value ?? "").trim().toLowerCase();
    let shown = 0;
    for (const link of items()) {
      const match = !query || (link.textContent ?? "").toLowerCase().includes(query);
      const row = link.closest("li");
      if (row) row.hidden = !match;
      if (match) shown += 1;
    }
    if (empty) empty.hidden = shown !== 0;
  };
  const openCommand = () => {
    if (!command) return;
    command.open = true;
    if (search) {
      search.value = "";
      filter();
      requestAnimationFrame(() => search.focus());
    }
  };
  const closeCommand = () => {
    if (!command) return;
    command.open = false;
    summary?.focus();
  };
  command?.addEventListener("toggle", () => {
    if (command.open) {
      filter();
      search?.focus();
    }
  });
  search?.addEventListener("input", filter);
  search?.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown") { event.preventDefault(); visible()[0]?.focus(); }
    if (event.key === "Escape") { event.preventDefault(); closeCommand(); }
  });
  list?.addEventListener("keydown", (event) => {
    const links = visible();
    const index = links.indexOf(document.activeElement);
    if (event.key === "ArrowDown") { event.preventDefault(); links[Math.min(index + 1, links.length - 1)]?.focus(); }
    if (event.key === "ArrowUp") { event.preventDefault(); if (index <= 0) search?.focus(); else links[index - 1]?.focus(); }
    if (event.key === "Home") { event.preventDefault(); links[0]?.focus(); }
    if (event.key === "End") { event.preventDefault(); links[links.length - 1]?.focus(); }
    if (event.key === "Escape") { event.preventDefault(); closeCommand(); }
  });
  document.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      if (command?.open) closeCommand(); else openCommand();
    }
  });
  items().forEach((link) => link.addEventListener("click", () => { if (command) command.open = false; }));
  document.addEventListener("click", (event) => {
    if (command?.open && !command.contains(event.target)) command.open = false;
  });
})();

/* Hero mini studio: a two-direction switch with a no-JS fallback. */
(() => {
  const studio = document.querySelector("[data-mini-studio]");
  if (!studio) return;
  const buttons = Array.from(studio.querySelectorAll("[data-mini-toggle]"));
  const cards = Array.from(studio.querySelectorAll("[data-mini-card]"));
  const live = document.getElementById("mini-live");
  const names = { a: "A, boundary trace", b: "B, instrument scale" };
  const apply = (key, announce) => {
    for (const button of buttons) button.setAttribute("aria-pressed", String(button.dataset.miniToggle === key));
    for (const card of cards) card.dataset.active = String(card.dataset.miniCard === key);
    if (announce && live) live.textContent = `Showing ${names[key] || key}.`;
  };
  for (const button of buttons) {
    button.disabled = false;
    button.addEventListener("click", () => apply(button.dataset.miniToggle, true));
  }
  studio.dataset.enhanced = "true";
  apply("a", false);
})();
