"""Platform paths and safe filesystem helpers."""

from __future__ import annotations

import contextlib
import os
import sys
import tempfile
from pathlib import Path


def default_data_dir() -> Path:
    override = os.environ.get("CUTLINE_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "Cutline"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Cutline"
    base = os.environ.get("XDG_DATA_HOME")
    return (Path(base) if base else Path.home() / ".local" / "share") / "cutline"


def private_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    with contextlib.suppress(OSError):
        path.chmod(0o700)
    return path


def atomic_write(path: Path, data: bytes, *, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temp = Path(temp_name)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def atomic_write_text(path: Path, text: str, *, mode: int = 0o600) -> None:
    atomic_write(path, text.encode("utf-8"), mode=mode)


def safe_join(base: Path, *parts: str) -> Path:
    """Resolve a path under an explicit root, rejecting traversal and escapes."""
    if not parts:
        raise ValueError("no path parts supplied")
    for part in parts:
        if not part or "\x00" in part:
            raise ValueError("empty or invalid path component")
        candidate = Path(part)
        if candidate.is_absolute() or any(piece == ".." for piece in candidate.parts):
            raise ValueError(f"unsafe path component: {part!r}")
    root = base.resolve()
    target = root.joinpath(*parts)
    parent = target.parent.resolve()
    if parent != root and root not in parent.parents:
        raise ValueError("path escapes the configured root")
    if target.exists() and target.is_symlink():
        raise ValueError("refusing to follow a symlink at the destination")
    return target
