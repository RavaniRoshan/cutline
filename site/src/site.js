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
    let timer = 0;
    const original = button.textContent || "Copy";
    button.addEventListener("click", async () => {
      const target = document.getElementById(button.dataset.copyTarget || "");
      if (!target) return;
      const text = (target.textContent || "").trim();
      clearTimeout(timer);
      try {
        await navigator.clipboard.writeText(text);
        button.textContent = "Copied";
        button.dataset.copied = "true";
      } catch {
        const range = document.createRange();
        range.selectNodeContents(target);
        const selection = getSelection();
        selection?.removeAllRanges();
        selection?.addRange(range);
        button.textContent = "Selected";
        button.dataset.copied = "true";
      }
      timer = window.setTimeout(() => {
        button.textContent = original;
        delete button.dataset.copied;
      }, 1800);
    });
  });

  /* Scroll cutline (fallback when GSAP is unavailable) ------------------ */
  const bar = document.getElementById("scroll-progress-bar");
  if (bar && !window.gsap) {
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

  /* Accessible tablists (install box + proof stage) --------------------- */
  const initTabs = (container) => {
    const tablist = container.querySelector('[role="tablist"]');
    if (!tablist) return;
    const tabs = Array.from(tablist.querySelectorAll('[role="tab"]'));
    if (!tabs.length) return;
    const panels = tabs
      .map((tab) => document.getElementById(tab.getAttribute("aria-controls") || ""))
      .filter(Boolean);

    const activate = (nextTab, focusTab, animate) => {
      const targetId = nextTab.getAttribute("aria-controls");
      for (const tab of tabs) {
        const selected = tab === nextTab;
        tab.setAttribute("aria-selected", String(selected));
        tab.tabIndex = selected ? 0 : -1;
      }
      for (const panel of panels) {
        const show = panel.id === targetId;
        panel.hidden = !show;
        if (show && animate) window.CutlineMotion?.animatePanel(panel);
      }
      if (focusTab) nextTab.focus();
    };

    tabs.forEach((tab, index) => {
      tab.addEventListener("click", () => activate(tab, false, true));
      tab.addEventListener("keydown", (event) => {
        let nextIndex = null;
        if (event.key === "ArrowRight" || event.key === "ArrowDown") {
          nextIndex = (index + 1) % tabs.length;
        } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
          nextIndex = (index - 1 + tabs.length) % tabs.length;
        } else if (event.key === "Home") {
          nextIndex = 0;
        } else if (event.key === "End") {
          nextIndex = tabs.length - 1;
        }
        if (nextIndex !== null) {
          event.preventDefault();
          activate(tabs[nextIndex], true, true);
        }
      });
    });

    container.dataset.enhanced = "true";
    const initial = tabs.find((tab) => tab.getAttribute("aria-selected") === "true") || tabs[0];
    activate(initial, false, false);
  };

  document.querySelectorAll("[data-install-tabs], [data-proof-tabs], [data-setup-mode-tabs]").forEach(initTabs);

  /* Proof stage: Studies A / B direction switch ------------------------- */
  const switcher = document.querySelector("[data-study-switcher]");
  if (switcher) {
    const buttons = Array.from(switcher.querySelectorAll("[data-study-toggle]"));
    const cards = Array.from(switcher.querySelectorAll("[data-study-card]"));
    const live = document.getElementById("study-switch-live");
    const names = {
      a: "Direction A, Signal / boundary trace",
      b: "Direction B, Plate / instrument scale",
    };
    const apply = (key, announce) => {
      for (const button of buttons) {
        button.setAttribute("aria-pressed", String(button.dataset.studyToggle === key));
      }
      for (const card of cards) {
        const active = card.dataset.studyCard === key;
        card.hidden = !active;
        card.dataset.active = String(active);
        if (active && announce) window.CutlineMotion?.animatePanel(card);
      }
      if (announce && live) {
        live.textContent = `Showing ${names[key] || key}.`;
      }
    };

    buttons.forEach((button, index) => {
      button.disabled = false;
      button.addEventListener("click", () => apply(button.dataset.studyToggle, true));
      button.addEventListener("keydown", (event) => {
        if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
          event.preventDefault();
          const next = buttons[(index + 1) % buttons.length];
          apply(next.dataset.studyToggle, true);
          next.focus();
        }
      });
    });

    switcher.dataset.enhanced = "true";
    apply("a", false);
  }

  /* Role workflow horizontal rail controls ------------------------------ */
  document.querySelectorAll("[data-role-rail]").forEach((section) => {
    const track = section.querySelector("[data-rail-track]");
    const prevBtn = section.querySelector("[data-rail-prev]");
    const nextBtn = section.querySelector("[data-rail-next]");
    if (!track || !prevBtn || !nextBtn) return;

    const stepPx = () => Math.max(280, Math.round(track.clientWidth * 0.72));
    const syncButtons = () => {
      const maxScroll = Math.max(0, track.scrollWidth - track.clientWidth - 4);
      prevBtn.disabled = track.scrollLeft <= 2;
      nextBtn.disabled = track.scrollLeft >= maxScroll;
    };

    prevBtn.addEventListener("click", () => {
      track.scrollBy({ left: -stepPx(), behavior: "smooth" });
    });
    nextBtn.addEventListener("click", () => {
      track.scrollBy({ left: stepPx(), behavior: "smooth" });
    });
    track.addEventListener("scroll", syncButtons, { passive: true });
    window.addEventListener("resize", syncButtons, { passive: true });
    syncButtons();
  });

  /* Workbench UI Library Taste Matcher ---------------------------------- */
  const tasteBox = document.querySelector("[data-taste-matcher]");
  if (tasteBox) {
    const btns = Array.from(tasteBox.querySelectorAll("[data-taste-btn]"));
    const cards = Array.from(tasteBox.querySelectorAll("[data-taste-panel]"));
    const activateTaste = (key) => {
      btns.forEach((btn) => btn.setAttribute("aria-pressed", String(btn.dataset.tasteBtn === key)));
      cards.forEach((panel) => {
        const show = panel.dataset.tastePanel === key;
        panel.hidden = !show;
        if (show) window.CutlineMotion?.animatePanel(panel);
      });
    };
    btns.forEach((btn) => {
      btn.addEventListener("click", () => activateTaste(btn.dataset.tasteBtn));
    });
    activateTaste(btns[0]?.dataset.tasteBtn || "tactile");
  }

  /* Docs hub instant search --------------------------------------------- */
  const hubSearch = document.querySelector("[data-docs-hub-search]");
  if (hubSearch) {
    const groups = Array.from(document.querySelectorAll("[data-doc-group]"));
    const cards = Array.from(document.querySelectorAll("[data-doc-card]"));
    const status = document.getElementById("docs-hub-status");
    const runHubFilter = () => {
      const q = (hubSearch.value || "").trim().toLowerCase();
      let shown = 0;
      for (const card of cards) {
        const hay = card.dataset.docSearch || "";
        const match = !q || hay.includes(q);
        card.hidden = !match;
        if (match) shown += 1;
      }
      for (const group of groups) {
        const anyVisible = Array.from(group.querySelectorAll("[data-doc-card]")).some((c) => !c.hidden);
        group.hidden = !anyVisible;
      }
      if (status) {
        status.textContent = q
          ? shown === 0
            ? `No guides match "${hubSearch.value.trim()}". Try ⌘K to search all pages.`
            : `Showing ${shown} of ${cards.length} guides`
          : "";
      }
    };
    hubSearch.addEventListener("input", runHubFilter);
  }

  /* Docs sidebar live filter -------------------------------------------- */
  const sidebarFilter = document.querySelector("[data-docs-sidebar-filter]");
  if (sidebarFilter) {
    const sidebar = sidebarFilter.closest(".docs-sidebar");
    const groups = Array.from(sidebar?.querySelectorAll("[data-sidebar-group]") ?? []);
    const items = Array.from(sidebar?.querySelectorAll("[data-sidebar-item]") ?? []);
    sidebarFilter.addEventListener("input", () => {
      const q = (sidebarFilter.value || "").trim().toLowerCase();
      for (const item of items) {
        const label = item.dataset.sidebarLabel || "";
        item.hidden = Boolean(q && !label.includes(q));
      }
      for (const group of groups) {
        const anyVisible = Array.from(group.querySelectorAll("[data-sidebar-item]")).some((el) => !el.hidden);
        group.hidden = !anyVisible;
      }
    });
  }

  /* Docs right-rail TOC scroll-spy -------------------------------------- */
  const tocSpy = document.querySelector("[data-toc-spy]");
  if (tocSpy) {
    const links = Array.from(tocSpy.querySelectorAll("[data-toc-link]"));
    const headings = links
      .map((link) => document.getElementById(link.dataset.tocLink || ""))
      .filter(Boolean);
    if (headings.length && "IntersectionObserver" in window) {
      const setActive = (id) => {
        for (const link of links) {
          const active = link.dataset.tocLink === id;
          link.classList.toggle("is-active", active);
          if (active) link.setAttribute("aria-current", "location");
          else link.removeAttribute("aria-current");
        }
      };
      setActive(headings[0].id);
      const observer = new IntersectionObserver(
        (entries) => {
          const visibleEntry = entries
            .filter((entry) => entry.isIntersecting)
            .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0];
          if (visibleEntry) setActive(visibleEntry.target.id);
        },
        { rootMargin: "-96px 0px -68% 0px", threshold: 0 }
      );
      headings.forEach((heading) => observer.observe(heading));
    }
  }
})();
