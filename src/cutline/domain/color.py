"""Resolved colour and token helpers."""

from __future__ import annotations

from dataclasses import dataclass

from cutline.domain.models import Brief, DirectionRecord

REQUIRED_SEMANTIC = (
    "surface",
    "raised_surface",
    "body",
    "muted",
    "link",
    "focus",
    "border",
    "action",
    "on_action",
    "error",
    "success",
    "explanatory_accent",
)


def _rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _luminance(hex_color: str) -> float:
    def linear(channel: int) -> float:
        c = channel / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = _rgb(hex_color)
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def contrast_ratio(foreground: str, background: str) -> float:
    lighter, darker = sorted((_luminance(foreground), _luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def meets_wcag(foreground: str, background: str, *, large_text: bool = False) -> bool:
    return contrast_ratio(foreground, background) >= (3.0 if large_text else 4.5)


@dataclass(frozen=True, slots=True)
class ResolvedTokens:
    values: dict[str, str]
    font_family: str
    font_family_display: str
    font_family_label: str
    radius: str
    display_size: str
    body_size: str
    label_size: str
    line_height: str
    letter_spacing: str

    def as_css_vars(self) -> str:
        variables = {
            "--ct-surface": self.values["surface"],
            "--ct-raised": self.values["raised_surface"],
            "--ct-body": self.values["body"],
            "--ct-muted": self.values["muted"],
            "--ct-link": self.values["link"],
            "--ct-focus": self.values["focus"],
            "--ct-border": self.values["border"],
            "--ct-action": self.values["action"],
            "--ct-on-action": self.values["on_action"],
            "--ct-error": self.values["error"],
            "--ct-success": self.values["success"],
            "--ct-accent": self.values["explanatory_accent"],
            "--ct-explanatory": self.values["explanatory_accent"],
            "--ct-font": self.font_family,
            "--ct-font-display": self.font_family_display,
            "--ct-font-label": self.font_family_label,
            "--ct-radius": self.radius,
            "--ct-display-size": self.display_size,
            "--ct-body-size": self.body_size,
            "--ct-label-size": self.label_size,
            "--ct-line": self.line_height,
            "--ct-tracking": self.letter_spacing,
        }
        return ";".join(f"{name}:{value}" for name, value in variables.items())


def resolve_tokens(direction: DirectionRecord, brief: Brief | None = None) -> ResolvedTokens:
    values = direction.colors.model_dump()
    font_family = direction.typography.body.font_family
    font_family_display = direction.typography.display.font_family
    font_family_label = direction.typography.label.font_family
    radius = direction.radius.control
    display_size = direction.typography.display.font_size
    body_size = direction.typography.body.font_size
    label_size = direction.typography.label.font_size
    line_height = direction.typography.body.line_height
    letter_spacing = direction.typography.display.letter_spacing
    if brief:
        for key, value in brief.brand_locks.items():
            if key in REQUIRED_SEMANTIC:
                values[key] = value
            elif key in {"font_family", "font_family_display", "font_family_label", "radius"}:
                if key == "font_family":
                    font_family = value
                elif key == "font_family_display":
                    font_family_display = value
                elif key == "font_family_label":
                    font_family_label = value
                else:
                    radius = value
    return ResolvedTokens(
        values,
        font_family,
        font_family_display,
        font_family_label,
        radius,
        display_size,
        body_size,
        label_size,
        line_height,
        letter_spacing,
    )


def contrast_findings(values: dict[str, str]) -> list[dict[str, str]]:
    pairs = [
        ("body", "surface", False),
        ("muted", "surface", False),
        ("link", "surface", False),
        ("body", "raised_surface", False),
        ("on_action", "action", False),
        ("focus", "surface", False),
        ("explanatory_accent", "surface", False),
    ]
    findings: list[dict[str, str]] = []
    for foreground, background, large in pairs:
        ratio = contrast_ratio(values[foreground], values[background])
        if ratio < (3.0 if large else 4.5):
            findings.append(
                {
                    "foreground": foreground,
                    "background": background,
                    "hex_foreground": values[foreground],
                    "hex_background": values[background],
                    "ratio": f"{ratio:.2f}",
                    "required": "3.0" if large else "4.5",
                }
            )
    return findings
