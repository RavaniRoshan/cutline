/* Progressive enhancement for the static Cutline site. */
(() => {
  const root = document.documentElement;
  const toggle = document.getElementById("theme-toggle");
  const storageKey = "cutline-theme";
  const read = () => {
    try { return localStorage.getItem(storageKey); } catch { return null; }
  };
  const save = (value) => {
    try { localStorage.setItem(storageKey, value); } catch { /* private mode */ }
  };
  const apply = (dark, persist) => {
    root.classList.toggle("dark", dark);
    if (toggle) {
      toggle.setAttribute("aria-pressed", String(dark));
      toggle.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
    }
    if (persist) save(dark ? "dark" : "light");
  };
  const stored = read();
  if (stored === "dark" || stored === "light") apply(stored === "dark", false);
  else if (matchMedia("(prefers-color-scheme: dark)").matches) apply(true, false);
  toggle?.addEventListener("click", () => apply(!root.classList.contains("dark"), true));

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
})();
