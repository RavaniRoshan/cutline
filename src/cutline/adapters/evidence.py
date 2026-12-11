"""Evidence import for local frame sequences.

No remote browser is involved. Images are validated by magic bytes and header
dimensions, deduplicated by content hash, copied under the private project
store and described by a normalized manifest.
"""

from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path
from typing import Any

from cutline.application.projects import ProjectStore
from cutline.domain.models import CutlineError, EvidenceManifest, canonical_hash
from cutline.paths import atomic_write, atomic_write_text, safe_join

MAX_TOTAL_BYTES = 25 * 1024 * 1024
MAX_EXPANDED_BYTES = 100 * 1024 * 1024
MAX_MEGAPIXELS = 25_000_000


def image_info(data: bytes) -> dict[str, Any]:
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
        return {"mime": "image/png", "extension": ".png", "width": width, "height": height}
    if data.startswith(b"\xff\xd8"):
        index = 2
        while index + 9 < len(data):
            if data[index] != 0xFF:
                index += 1
                continue
            marker = data[index + 1]
            index += 2
            if marker in {0xD8, 0xD9}:
                continue
            if index + 2 > len(data):
                break
            length = struct.unpack(">H", data[index : index + 2])[0]
            if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
                height, width = struct.unpack(">HH", data[index + 3 : index + 7])
                return {"mime": "image/jpeg", "extension": ".jpg", "width": width, "height": height}
            index += length
    raise CutlineError("INVALID_INPUT", "Evidence frames must be PNG or JPEG images.")


def import_evidence(store: ProjectStore, manifest_path: Path, *, project_id: str) -> dict[str, Any]:
    manifest_path = manifest_path.expanduser().resolve()
    if not manifest_path.exists():
        raise CutlineError("INVALID_INPUT", f"Evidence manifest does not exist: {manifest_path.name}")
    if manifest_path.stat().st_size > 256 * 1024:
        raise CutlineError("INVALID_INPUT", "Evidence manifest is too large.")
    try:
        manifest = EvidenceManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    except Exception as error:
        raise CutlineError("INVALID_INPUT", f"Invalid evidence manifest: {error}") from error
    if manifest.project_id != project_id:
        raise CutlineError("INVALID_INPUT", "The manifest project_id does not match --project.")
    store.create(project_id)
    source_root = manifest_path.parent.resolve()
    frames: list[dict[str, Any]] = []
    accepted: list[tuple[dict[str, Any], Any]] = []
    total = 0
    seen_hashes: set[str] = set()
    warnings: list[str] = []
    for frame in sorted(manifest.frames, key=lambda item: item.timestamp_ms):
        path = safe_join(source_root, frame.path)
        if not path.is_file():
            raise CutlineError("INVALID_INPUT", f"Missing evidence frame: {frame.path}")
        data = path.read_bytes()
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise CutlineError("INVALID_INPUT", "Evidence frames exceed the 25 MiB limit.")
        info = image_info(data)
        megapixels = info["width"] * info["height"]
        if megapixels > MAX_MEGAPIXELS:
            raise CutlineError("INVALID_INPUT", f"Evidence frame exceeds 25 megapixels: {frame.path}")
        digest = hashlib.sha256(data).hexdigest()
        if frame.sha256 and frame.sha256 != digest:
            raise CutlineError("INVALID_INPUT", f"Evidence frame hash does not match: {frame.path}")
        if digest in seen_hashes:
            warnings.append(f"Duplicate frame omitted: {frame.path}")
            continue
        seen_hashes.add(digest)
        row = {
                "timestamp_ms": frame.timestamp_ms,
                "sha256": digest,
                "bytes": len(data),
                "mime": info["mime"],
                "width": info["width"],
                "height": info["height"],
                "caption": frame.caption,
                "source_name": Path(frame.path).name,
            }
        frames.append(row)
        accepted.append((row, frame))
    if not frames:
        raise CutlineError("INVALID_INPUT", "No unique evidence frames remain.")
    if sum(item["bytes"] for item in frames) > MAX_EXPANDED_BYTES:
        raise CutlineError("INVALID_INPUT", "Expanded evidence exceeds the 100 MiB limit.")
    if len(frames) < len(manifest.frames):
        warnings.append("Duplicate images were deduplicated.")
    times = [item["timestamp_ms"] for item in frames]
    if times != sorted(times):
        warnings.append("Frames were reordered by timestamp.")
    if not times or times[0] > 0:
        warnings.append("The first frame does not start at 0 ms; the onset is unknown before it.")
    evidence_id = "ev-" + canonical_hash(
        {
            "frames": [(item["timestamp_ms"], item["sha256"]) for item in frames],
            "duration_ms": manifest.duration_ms,
            "rights": manifest.rights.model_dump(mode="json"),
            "source_kind": manifest.source_kind,
        }
    )[:12]
    target = store.project_dir(project_id) / "evidence" / evidence_id
    if target.exists():
        warnings.append("This evidence pack already exists; the stored copy was reused.")
    else:
        target.mkdir(parents=True, mode=0o700)
        for index, (item, original) in enumerate(accepted):
            data = safe_join(source_root, original.path).read_bytes()
            extension = ".png" if item["mime"] == "image/png" else ".jpg"
            name = f"frame-{index + 1:04d}{extension}"
            atomic_write(target / name, data)
            item["stored_name"] = name
        normalized = {
            "schema_version": "1.0",
            "evidence_id": evidence_id,
            "project_id": project_id,
            "source_kind": manifest.source_kind,
            "duration_ms": manifest.duration_ms,
            "frames": frames,
            "rights": manifest.rights.model_dump(mode="json"),
            "notes": manifest.notes,
            "warnings": warnings,
            "share_allowed": manifest.rights.media in {"original", "permitted"}
            and "redistribute" in manifest.rights.permitted_uses,
        }
        atomic_write_text(target / "manifest.json", json.dumps(normalized, indent=2) + "\n")
    return {
        "evidence_id": evidence_id,
        "frames": len(frames),
        "warnings": warnings,
        "project_id": project_id,
        "path": f"evidence/{evidence_id}/manifest.json",
        "private": True,
        "share_allowed": manifest.rights.media in {"original", "permitted"}
        and "redistribute" in manifest.rights.permitted_uses,
    }
