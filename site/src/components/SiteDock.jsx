import React, { useEffect, useRef, useState } from "react";
import { Moon, Sun, Volume2, VolumeX } from "lucide-react";
import markUrl from "../logo-mark.svg";

const LINKS = [
  ["Studio", "demo/studies.html"],
  ["Gallery", "gallery.html"],
  ["Motion", "motion.html"],
  ["Docs", "docs/index.html"],
  ["GitHub", "https://github.com/RavaniRoshan/cutline"],
];

/**
 * Floating quick-controls dock — the React twin of the Python pages'
 * `.space-dock` (see site/src/tactile-spaceui.js). Sound is off by
 * default and only plays after the user enables it here.
 */
export default function SiteDock() {
  const [soundOn, setSoundOn] = useState(false);
  const [dark, setDark] = useState(false);
  const ctxRef = useRef(null);

  useEffect(() => {
    try {
      setSoundOn(localStorage.getItem("cutline-dock-sound") === "on");
      setDark(document.documentElement.classList.contains("dark"));
    } catch {
      setSoundOn(false);
    }
  }, []);

  const toggleTheme = () => {
    const next = !document.documentElement.classList.contains("dark");
    document.documentElement.classList.toggle("dark", next);
    setDark(next);
    try {
      localStorage.setItem("cutline-theme", next ? "dark" : "light");
    } catch {
      /* private mode: keep in-memory state only */
    }
  };

  const toggleSound = () => {
    const next = !soundOn;
    setSoundOn(next);
    try {
      localStorage.setItem("cutline-dock-sound", next ? "on" : "off");
    } catch {
      /* private mode: keep in-memory state only */
    }
  };

  const blip = () => {
    if (!soundOn) return;
    try {
      ctxRef.current ??= new (window.AudioContext || window.webkitAudioContext)();
      const ctx = ctxRef.current;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.frequency.value = 660;
      gain.gain.setValueAtTime(0.06, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.09);
      osc.connect(gain).connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.1);
    } catch {
      /* audio unavailable: navigation still works */
    }
  };

  return (
    <nav className="site-dock" aria-label="Quick controls">
      <a className="dock-brand" href="./" aria-label="Cutline home" onClick={blip}>
        <img src={markUrl} alt="" width="22" height="22" />
      </a>
      {LINKS.map(([label, href]) => (
        <a key={label} href={href} onClick={blip}>
          <span className="dock-label">{label}</span>
        </a>
      ))}
      <button
        type="button"
        className="dock-theme"
        aria-pressed={dark}
        aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
        onClick={toggleTheme}
      >
        {dark ? <Sun size={16} aria-hidden="true" /> : <Moon size={16} aria-hidden="true" />}
        <span className="dock-label">{dark ? "Light" : "Dark"}</span>
      </button>
      <button
        type="button"
        className="dock-sound"
        aria-pressed={soundOn}
        aria-label={soundOn ? "Mute UI sounds" : "Unmute UI sounds"}
        onClick={toggleSound}
      >
        {soundOn ? <Volume2 size={16} aria-hidden="true" /> : <VolumeX size={16} aria-hidden="true" />}
        <span className="dock-label">{soundOn ? "Sound" : "Muted"}</span>
      </button>
    </nav>
  );
}
