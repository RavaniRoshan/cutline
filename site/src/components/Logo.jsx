import React from "react";
import markUrl from "../logo-mark.svg";

/**
 * Cutline lockup: the Cut mark + lowercase wordmark.
 * `variant="light"` is for dark backgrounds (wordmark in warm white).
 */
export default function Logo({ variant = "dark", markSize = 30, fontSize = 25 }) {
  const ink = variant === "light" ? "#FFF7ED" : "#1A1718";
  return (
    <span className="cutline-logo" style={{ display: "inline-flex", alignItems: "center", gap: "10px" }}>
      <img
        src={markUrl}
        alt=""
        aria-hidden="true"
        width={markSize}
        height={markSize}
        style={{ display: "block", borderRadius: `${markSize * 0.25}px` }}
      />
      <span
        className="cutline-logo-text"
        style={{
          fontFamily: "'Plus Jakarta Sans', Arial, sans-serif",
          fontWeight: 800,
          fontSize: `${fontSize}px`,
          letterSpacing: "-0.045em",
          lineHeight: 1,
          color: ink,
        }}
      >
        cutline
      </span>
    </span>
  );
}
