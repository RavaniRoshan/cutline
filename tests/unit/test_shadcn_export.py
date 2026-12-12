from __future__ import annotations

import re

import pytest

from cutline.data import backstop_brief, get_direction, load_directions
from cutline.domain.color import contrast_ratio, resolve_tokens
from cutline.domain.compiler import shadcn_tokens_css

REQUIRED = {
    "background",
    "foreground",
    "card",
    "card-foreground",
    "popover",
    "popover-foreground",
    "primary",
    "primary-foreground",
    "secondary",
    "secondary-foreground",
    "muted",
    "muted-foreground",
    "accent",
    "accent-foreground",
    "destructive",
    "destructive-foreground",
    "border",
    "input",
    "ring",
    "chart-1",
    "chart-2",
    "chart-3",
    "chart-4",
    "chart-5",
    "radius",
    "font-sans",
    "font-serif",
    "font-mono",
}


@pytest.mark.parametrize("direction_id", list(load_directions()))
def test_shadcn_export_is_complete_and_maps_semantic_roles(direction_id):
    brief = backstop_brief()
    direction = get_direction(direction_id)
    css = shadcn_tokens_css(direction, brief)
    values = dict(re.findall(r"--([a-z0-9-]+):\s*([^;]+);", css.split("@theme inline", 1)[0]))
    assert set(values) >= REQUIRED
    resolved = resolve_tokens(direction, brief).values
    assert values["background"] == resolved["surface"]
    assert values["foreground"] == resolved["body"]
    assert values["primary"] == resolved["action"]
    assert values["primary-foreground"] == resolved["on_action"]
    assert values["border"] == resolved["border"]
    assert values["ring"] == resolved["focus"]
    assert values["radius"] == direction.radius.surface
    assert "--primary-foreground" in css
    assert "@theme inline" in css
    assert "--color-primary: var(--primary);" in css
    assert "--radius-lg: var(--radius);" in css
    assert "http://" not in css and "https://" not in css
    assert contrast_ratio(values["primary-foreground"], values["primary"]) >= 4.5
    assert contrast_ratio(values["destructive-foreground"], values["destructive"]) >= 4.5


def test_shadcn_export_has_no_invented_dark_block():
    css = shadcn_tokens_css(get_direction("signal"), backstop_brief())
    assert ".dark" not in css


def test_compose_creates_shadcn_artifacts(service):
    from cutline.data import backstop_brief

    brief = backstop_brief()
    result = service.compose_studies(brief, direction_ids=["signal", "plate"])
    names = service.store.artifact_names(brief.project_id, result["revision"])
    assert any(name.startswith("tokens-shadcn-") for name in names)
    selected = service.select_direction(brief.project_id, result["revision"], result["candidates"][0]["candidate_id"])
    names = service.store.artifact_names(brief.project_id, selected["revision"])
    assert "tokens-shadcn.css" in names
