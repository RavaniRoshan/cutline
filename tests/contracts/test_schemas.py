from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = {
    "brief": "Brief",
    "reference": "ReferenceRecord",
    "direction": "DirectionRecord",
    "selection": "Selection",
    "scene": "Scene",
    "review": "ReviewReport",
}


def test_schema_generation_is_reproducible():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_schemas.py"), "--check"],
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr + result.stdout


@pytest.mark.parametrize("example,model", EXAMPLES.items())
def test_example_payloads_validate(example: str, model: str):
    schema = json.loads((ROOT / "schemas" / f"{model}.schema.json").read_text())
    payload = json.loads((ROOT / "schemas" / "examples" / f"{example}.json").read_text())
    Draft202012Validator(schema).validate(payload)


def test_schema_rejects_bad_enum_and_missing_required():
    schema = json.loads((ROOT / "schemas" / "Brief.schema.json").read_text())
    payload = json.loads((ROOT / "schemas" / "examples" / "brief.json").read_text())
    validator = Draft202012Validator(schema)
    bad_enum = {**payload, "story": {**payload["story"], "purpose": "nope"}}
    assert list(validator.iter_errors(bad_enum))
    missing = {key: value for key, value in payload.items() if key != "headline"}
    assert list(validator.iter_errors(missing))


def test_typescript_contracts_compile():
    tsc = ROOT / "studio" / "node_modules" / ".bin" / "tsc"
    if not tsc.exists():
        pytest.skip("TypeScript is not installed; run: pnpm --dir studio install")
    result = subprocess.run(
        [str(tsc), "--noEmit", "--strict", "--target", "ES2022", "--module", "ESNext", "--moduleResolution", "bundler", str(ROOT / "schemas" / "contracts.ts")],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert result.returncode == 0, result.stdout + result.stderr
