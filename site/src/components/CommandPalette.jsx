import React, { useEffect, useMemo, useRef, useState } from "react";
import { Dialog, DialogPortal, DialogBackdrop, DialogViewport, DialogPopup } from "@/components/ui/dialog";

/* Same page set as the Python pages' command palette (build.py command_items). */
const ITEMS = [
  ["Home", "./"],
  ["Directions", "gallery.html"],
  ["Gallery", "gallery.html"],
  ["Motion reference", "motion.html"],
  ["Interactive studies", "demo/studies.html"],
  ["Quick start", "docs/quickstart.html"],
  ["Space UI + Base UI", "docs/space-ui.html"],
  ["CLI", "docs/cli.html"],
  ["MCP tools", "docs/mcp.html"],
  ["Architecture", "docs/architecture.html"],
  ["Privacy", "docs/privacy.html"],
  ["Release report", "docs/release.html"],
  ["Build status", "docs/status.html"],
  ["Contributing", "docs/contributing.html"],
  ["Troubleshooting", "docs/troubleshooting.html"],
  ["Changelog", "docs/changelog.html"],
];

export default function CommandPalette() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef(null);

  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((v) => !v);
      }
    };
    const onEvent = () => setOpen(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener("cutline:open-palette", onEvent);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("cutline:open-palette", onEvent);
    };
  }, []);

  useEffect(() => {
    if (open) {
      setQuery("");
      setActive(0);
      const t = setTimeout(() => inputRef.current?.focus(), 60);
      return () => clearTimeout(t);
    }
  }, [open]);

  const filtered = useMemo(
    () => ITEMS.filter(([label]) => label.toLowerCase().includes(query.trim().toLowerCase())),
    [query]
  );

  const go = (href) => {
    window.location.href = href;
  };

  const onInputKey = (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => Math.min(filtered.length - 1, a + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(0, a - 1));
    } else if (e.key === "Enter" && filtered[active]) {
      go(filtered[active][1]);
    }
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogPortal>
        <DialogBackdrop />
        <DialogViewport>
          <DialogPopup showCloseButton={false} style={{ maxWidth: "560px", width: "calc(100vw - 32px)" }}>
            <div style={{ padding: "6px 6px 10px" }}>
              <input
                ref={inputRef}
                value={query}
                onChange={(e) => { setQuery(e.target.value); setActive(0); }}
                onKeyDown={onInputKey}
                placeholder="Filter pages…"
                aria-label="Filter pages"
                style={{
                  width: "100%",
                  boxSizing: "border-box",
                  padding: "12px 14px",
                  borderRadius: "12px",
                  border: "1px solid var(--border)",
                  background: "var(--popover)",
                  color: "var(--popover-foreground)",
                  fontFamily: "'Plus Jakarta Sans', Arial, sans-serif",
                  fontSize: "15px",
                  outline: "2px solid #d55e1e",
                  outlineOffset: "1px",
                }}
              />
              <div role="listbox" aria-label="Pages" style={{ marginTop: "8px", maxHeight: "320px", overflowY: "auto" }}>
                {filtered.map(([label, href], i) => (
                  <button
                    key={label + href}
                    type="button"
                    role="option"
                    aria-selected={i === active}
                    onMouseEnter={() => setActive(i)}
                    onClick={() => go(href)}
                    style={{
                      display: "flex",
                      width: "100%",
                      alignItems: "center",
                      justifyContent: "space-between",
                      padding: "10px 12px",
                      borderRadius: "10px",
                      border: 0,
                      cursor: "pointer",
                      textAlign: "left",
                      fontFamily: "'Plus Jakarta Sans', Arial, sans-serif",
                      fontSize: "14px",
                      fontWeight: 600,
                      color: "var(--popover-foreground)",
                      background: i === active ? "var(--accent)" : "transparent",
                    }}
                  >
                    <span>{label}</span>
                    <span style={{ color: "var(--muted-foreground)", fontWeight: 400, fontSize: "12px" }}>{href}</span>
                  </button>
                ))}
                {!filtered.length && (
                  <p style={{ padding: "12px", color: "#6b5d52", fontSize: "14px" }}>No page matches.</p>
                )}
              </div>
              <p style={{ margin: "10px 4px 2px", color: "var(--muted-foreground)", fontSize: "12px" }}>
                Arrow keys move · Enter opens · ⌘K or Ctrl+K · Esc closes
              </p>
            </div>
          </DialogPopup>
        </DialogViewport>
      </DialogPortal>
    </Dialog>
  );
}
