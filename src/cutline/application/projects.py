"""Private project state, immutable revisions and controlled exports."""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cutline.domain.models import Brief, CutlineError, canonical_hash
from cutline.paths import atomic_write, atomic_write_text, default_data_dir, private_dir, safe_join

try:  # POSIX
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None  # type: ignore[assignment]

try:  # Windows
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None  # type: ignore[assignment]

PROJECT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

_LOCK = threading.RLock()


@dataclass(frozen=True, slots=True)
class ProjectInfo:
    id: str
    path: Path
    current_revision: int
    created_at: str


class ProjectStore:
    """A store scoped to one configured root or the private per-user directory."""

    def __init__(self, root: Path | None = None, *, base: Path | None = None) -> None:
        if base is not None:
            self.root = Path(root).resolve() if root is not None else None
            self.base = private_dir(Path(base).expanduser().resolve())
            return
        if root is not None:
            root = Path(root).expanduser()
            if not root.exists() or not root.is_dir():
                raise CutlineError("INVALID_INPUT", f"Project root does not exist: {root}", recovery="Pass an existing directory to --root.")
            self.root = root.resolve()
            self.base = private_dir(self.root / ".cutline")
        else:
            self.root = None
            self.base = private_dir(default_data_dir())

    # -- project lifecycle -------------------------------------------------
    def projects_dir(self) -> Path:
        return private_dir(self.base / "projects")

    def project_dir(self, project_id: str) -> Path:
        if not PROJECT_ID_RE.fullmatch(project_id):
            raise CutlineError("INVALID_INPUT", "Project IDs are lowercase letters, digits and hyphens.", recovery="Use a stable lowercase project ID.")
        return safe_join(self.projects_dir(), project_id)

    def exists(self, project_id: str) -> bool:
        return (self.project_dir(project_id) / "project.json").exists()

    def create(self, project_id: str) -> ProjectInfo:
        with self.lock(project_id):
            return self._create_locked(project_id)

    def _create_locked(self, project_id: str) -> ProjectInfo:
        path = self.project_dir(project_id)
        if (path / "project.json").exists():
            return self.info(project_id)
        private_dir(path)
        private_dir(path / "revisions")
        private_dir(path / "exports")
        private_dir(path / "evidence")
        private_dir(path / "jobs")
        created = datetime.now(UTC).isoformat(timespec="seconds")
        payload = {
            "schema_version": "1.0",
            "project_id": project_id,
            "created_at": created,
            "current_revision": 0,
        }
        atomic_write_text(path / "project.json", json.dumps(payload, indent=2) + "\n")
        atomic_write_text(path / "targets.json", json.dumps({"targets": {}}, indent=2) + "\n")
        return ProjectInfo(project_id, path, 0, created)

    def info(self, project_id: str) -> ProjectInfo:
        path = self.project_dir(project_id)
        data = self._read_json(path / "project.json")
        pointer = int(data.get("current_revision", 0))
        revisions = path / "revisions"
        on_disk = 0
        if revisions.exists():
            on_disk = max(
                (int(child.name) for child in revisions.iterdir() if child.is_dir() and child.name.isdigit()),
                default=0,
            )
        # A crash after the atomic rename but before the pointer update leaves a
        # complete revision. Reconcile forward; never silently delete it.
        return ProjectInfo(project_id, path, max(pointer, on_disk), str(data.get("created_at", "")))

    def list_projects(self) -> list[ProjectInfo]:
        found: list[ProjectInfo] = []
        if not self.projects_dir().exists():
            return found
        for child in sorted(self.projects_dir().iterdir()):
            if child.is_dir() and (child / "project.json").exists():
                try:
                    found.append(self.info(child.name))
                except (CutlineError, ValueError):
                    continue
        return found

    # -- revisions ---------------------------------------------------------
    def revision_dir(self, project_id: str, revision: int) -> Path:
        if revision < 1 or revision > 1_000_000:
            raise CutlineError("INVALID_INPUT", "Revision must be between 1 and 1000000.")
        return safe_join(self.project_dir(project_id), "revisions", str(revision))

    def latest_revision(self, project_id: str) -> int:
        return self.info(project_id).current_revision

    def save_revision(
        self,
        project_id: str,
        brief: Brief,
        artifacts: dict[str, str | bytes],
        *,
        expected_revision: int | None = None,
    ) -> int:
        """Write one immutable revision and advance the project pointer."""
        with self.lock(project_id):
            info = self.info(project_id) if self.exists(project_id) else self._create_locked(project_id)
            current = info.current_revision
            if expected_revision is not None and expected_revision != current:
                raise CutlineError(
                    "REVISION_CONFLICT",
                    "The project changed since it was read.",
                    retryable=False,
                    current_revision=current,
                    recovery="Reload the latest revision before writing.",
                )
            revision = current + 1
            target = self.revision_dir(project_id, revision)
            if target.exists():
                raise CutlineError("REVISION_CONFLICT", "That revision already exists.", current_revision=current)
            staging = safe_join(self.project_dir(project_id), f".staging-{revision}-{os.getpid()}-{int(time.time() * 1000)}")
            staging.mkdir(mode=0o700)
            try:
                atomic_write_text(staging / "brief.json", brief.model_dump_json(indent=2) + "\n")
                for name, content in artifacts.items():
                    if not name or name.startswith(".") or "/" in name or "\\" in name:
                        raise ValueError(f"artifact names must be flat file names: {name!r}")
                    if name == "brief.json":
                        raise ValueError("brief.json is reserved for the validated brief")
                    if isinstance(content, str):
                        atomic_write_text(staging / name, content)
                    else:
                        atomic_write(staging / name, content)
                target.parent.mkdir(parents=True, exist_ok=True)
                staging.rename(target)
            except BaseException:
                shutil.rmtree(staging, ignore_errors=True)
                raise
            payload = self._read_json(self.project_dir(project_id) / "project.json")
            payload["current_revision"] = revision
            payload["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
            atomic_write_text(self.project_dir(project_id) / "project.json", json.dumps(payload, indent=2) + "\n")
            return revision

    def read(self, project_id: str, revision: int | None, name: str) -> bytes:
        if not name or "/" in name or "\\" in name or name.startswith("."):
            raise CutlineError("INVALID_INPUT", "Artifact names are flat file names.")
        rev = self.latest_revision(project_id) if revision is None else revision
        path = safe_join(self.revision_dir(project_id, rev), name)
        if not path.exists():
            raise CutlineError(
                "ARTIFACT_EXPIRED",
                f"{name} is not available at revision {rev}.",
                recovery="Recompile or read the manifest for available artifacts.",
            )
        return path.read_bytes()

    def read_json(self, project_id: str, revision: int | None, name: str) -> dict[str, Any]:
        return json.loads(self.read(project_id, revision, name).decode("utf-8"))

    def has_artifact(self, project_id: str, revision: int, name: str) -> bool:
        if not name or "/" in name or "\\" in name or name.startswith("."):
            return False
        return (self.revision_dir(project_id, revision) / name).is_file()

    def artifact_names(self, project_id: str, revision: int) -> list[str]:
        directory = self.revision_dir(project_id, revision)
        if not directory.exists():
            return []
        return sorted(child.name for child in directory.iterdir() if child.is_file())

    def save_export(self, project_id: str, revision: int, name: str, content: bytes) -> Path:
        with self.lock(project_id):
            target = safe_join(self.project_dir(project_id), "exports", str(revision), name)
            atomic_write(target, content)
            return target

    # -- targets -----------------------------------------------------------
    def targets(self, project_id: str) -> dict[str, Any]:
        path = self.project_dir(project_id) / "targets.json"
        if not path.exists():
            return {}
        return self._read_json(path).get("targets", {})

    def configure_target(self, project_id: str, target_id: str, origin: str, routes: list[str] | None = None) -> dict[str, Any]:
        from urllib.parse import urlparse

        parsed = urlparse(origin)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise CutlineError("INVALID_INPUT", "A target origin must be an http(s) origin, such as http://127.0.0.1:8787.")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise CutlineError("INVALID_INPUT", "Target origins cannot carry credentials, a query or a fragment.")
        if parsed.path not in {"", "/"}:
            raise CutlineError("INVALID_INPUT", "A target origin cannot include a path.")
        safe_routes = routes or ["/"]
        for route in safe_routes:
            if not route.startswith("/") or ".." in route or "\x00" in route:
                raise CutlineError("INVALID_INPUT", f"Unsafe target route: {route!r}")
        with self.lock(project_id):
            if not self.exists(project_id):
                self._create_locked(project_id)
            path = self.project_dir(project_id) / "targets.json"
            data = self._read_json(path)
            data.setdefault("targets", {})[target_id] = {
                "origin": f"{parsed.scheme}://{parsed.netloc}",
                "routes": safe_routes,
                "configured_at": datetime.now(UTC).isoformat(timespec="seconds"),
            }
            atomic_write_text(path, json.dumps(data, indent=2) + "\n")
            return data["targets"][target_id]

    def remove_target(self, project_id: str, target_id: str) -> bool:
        with self.lock(project_id):
            if not self.exists(project_id):
                raise CutlineError("NO_MATCH", f"Unknown project {project_id}.")
            path = self.project_dir(project_id) / "targets.json"
            data = self._read_json(path) if path.exists() else {"targets": {}}
            targets = data.setdefault("targets", {})
            if target_id not in targets:
                return False
            del targets[target_id]
            atomic_write_text(path, json.dumps(data, indent=2) + "\n")
            return True

    # -- visual baselines --------------------------------------------------
    def baselines_dir(self, project_id: str) -> Path:
        return private_dir(self.project_dir(project_id) / "baselines")

    @staticmethod
    def _baseline_key(route: str, width: int) -> str:
        return f"{route}@{int(width)}"

    @staticmethod
    def _baseline_filename(route: str, width: int) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", route.strip("/").lower()).strip("-")[:24] or "root"
        digest = canonical_hash(route)[:8]
        return f"baseline-{slug}-{digest}-{int(width)}.png"

    def save_baseline(
        self,
        project_id: str,
        *,
        route: str,
        width: int,
        png_bytes: bytes,
        browser: str,
        browser_version: str,
        platform_name: str,
        source_job_id: str | None = None,
    ) -> dict[str, Any]:
        import hashlib

        if not route.startswith("/") or ".." in route or "\x00" in route:
            raise CutlineError("INVALID_INPUT", f"Unsafe baseline route: {route!r}")
        if not (240 <= int(width) <= 4320):
            raise CutlineError("INVALID_INPUT", "Baseline viewport width must be between 240 and 4320.")
        with self.lock(project_id):
            if not self.exists(project_id):
                raise CutlineError("NO_MATCH", f"Unknown project {project_id}.")
            directory = self.baselines_dir(project_id)
            filename = self._baseline_filename(route, width)
            png_path = safe_join(directory, filename)
            atomic_write(png_path, png_bytes)
            index_path = safe_join(directory, "baselines.json")
            data = self._read_json(index_path) if index_path.exists() else {"baselines": {}}
            entry = {
                "key": self._baseline_key(route, width),
                "route": route,
                "width": int(width),
                "file": filename,
                "sha256": hashlib.sha256(png_bytes).hexdigest(),
                "bytes": len(png_bytes),
                "browser": browser,
                "browser_version": browser_version,
                "platform": platform_name,
                "source_job_id": source_job_id,
                "approved_at": datetime.now(UTC).isoformat(timespec="seconds"),
            }
            data.setdefault("baselines", {})[entry["key"]] = entry
            atomic_write_text(index_path, json.dumps(data, indent=2) + "\n")
            return entry

    def load_baseline(self, project_id: str, *, route: str, width: int) -> tuple[dict[str, Any], bytes] | None:
        directory = self.project_dir(project_id) / "baselines"
        index_path = directory / "baselines.json"
        if not index_path.exists():
            return None
        data = self._read_json(index_path)
        entry = data.get("baselines", {}).get(self._baseline_key(route, width))
        if not isinstance(entry, dict) or not entry.get("file"):
            return None
        png_path = safe_join(directory, str(entry["file"]))
        if not png_path.exists():
            return None
        return entry, png_path.read_bytes()

    def list_baselines(self, project_id: str) -> list[dict[str, Any]]:
        if not self.exists(project_id):
            raise CutlineError("NO_MATCH", f"Unknown project {project_id}.")
        index_path = self.project_dir(project_id) / "baselines" / "baselines.json"
        if not index_path.exists():
            return []
        data = self._read_json(index_path)
        rows = list(data.get("baselines", {}).values())
        return sorted(rows, key=lambda row: (str(row.get("route", "")), int(row.get("width", 0))))

    def clear_baselines(self, project_id: str) -> int:
        with self.lock(project_id):
            if not self.exists(project_id):
                raise CutlineError("NO_MATCH", f"Unknown project {project_id}.")
            directory = self.project_dir(project_id) / "baselines"
            if not directory.exists():
                return 0
            index_path = directory / "baselines.json"
            count = 0
            if index_path.exists():
                data = self._read_json(index_path)
                count = len(data.get("baselines", {}))
            for child in list(directory.iterdir()):
                if child.is_file() and child.suffix == ".png":
                    child.unlink(missing_ok=True)
            atomic_write_text(index_path, json.dumps({"baselines": {}}, indent=2) + "\n")
            return count

    # -- idempotency -------------------------------------------------------
    def _idempotency_path(self, project_id: str) -> Path:
        return self.project_dir(project_id) / "idempotency.json"

    def idempotent_revision(self, project_id: str, key: str, request_hash: str) -> int | None:
        if not __import__("re").fullmatch(r"[A-Za-z0-9._:-]{1,128}", key):
            raise CutlineError("INVALID_INPUT", "Idempotency keys use letters, digits, dot, underscore, colon or hyphen.")
        with self.lock(project_id):
            path = self._idempotency_path(project_id)
            if not path.exists():
                return None
            data = self._read_json(path)
            entry = data.get(key)
            if entry is None:
                return None
            if entry.get("request_hash") != request_hash:
                raise CutlineError(
                    "REVISION_CONFLICT",
                    "That idempotency key was already used for a different request.",
                    current_revision=self.latest_revision(project_id),
                    recovery="Use a new key for changed input.",
                )
            return int(entry.get("revision", 0)) or None

    def remember_idempotency(self, project_id: str, key: str, request_hash: str, revision: int) -> None:
        with self.lock(project_id):
            path = self._idempotency_path(project_id)
            data = self._read_json(path) if path.exists() else {}
            data[key] = {"request_hash": request_hash, "revision": revision}
            atomic_write_text(path, json.dumps(data, indent=2, sort_keys=True) + "\n")

    # -- maintenance -------------------------------------------------------
    def cleanup_plan(self, project_id: str | None = None, *, min_age_days: int = 7) -> list[dict[str, Any]]:
        cutoff = time.time() - min_age_days * 86400
        found: list[dict[str, Any]] = []
        projects = [self.project_dir(project_id)] if project_id else [p.path for p in self.list_projects()]
        for path in projects:
            if not path.exists():
                continue
            for kind in ("exports", "evidence", "jobs"):
                directory = path / kind
                if not directory.exists():
                    continue
                for child in directory.rglob("*"):
                    if child.is_file() and child.stat().st_mtime < cutoff:
                        found.append({
                            "project_id": path.name,
                            "path": str(child.relative_to(path)),
                            "bytes": child.stat().st_size,
                            "age_days": round((time.time() - child.stat().st_mtime) / 86400, 1),
                        })
        return sorted(found, key=lambda row: (row["project_id"], row["path"]))

    def cleanup(self, project_id: str | None = None, *, min_age_days: int = 7, dry_run: bool = True) -> list[dict[str, Any]]:
        rows = self.cleanup_plan(project_id, min_age_days=min_age_days)
        if not dry_run:
            for row in rows:
                target = self.project_dir(row["project_id"]) / row["path"]
                target.unlink(missing_ok=True)
        return rows

    # -- locking and helpers ----------------------------------------------
    @contextmanager
    def lock(self, project_id: str) -> Iterator[None]:
        with _LOCK:
            path = self.project_dir(project_id)
            private_dir(path)
            lock_path = path / ".lock"
            with open(lock_path, "a+b") as handle:
                if fcntl is not None:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                elif msvcrt is not None:  # pragma: no cover - Windows
                    msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                try:
                    yield
                finally:
                    if fcntl is not None:
                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
                    elif msvcrt is not None:  # pragma: no cover - Windows
                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any]:
        if not path.exists():
            raise CutlineError("INVALID_INPUT", f"Missing project file: {path.name}", recovery="Create or re-import the project first.")
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise CutlineError("INVALID_INPUT", f"Corrupt project file {path.name}: {error}", recovery="Restore from a backup or re-import the brief.") from error


def short_project_id(seed: str, prefix: str = "draft") -> str:
    """A stable, non-personal project ID from a summary."""
    slug = re.sub(r"[^a-z0-9]+", "-", seed.lower()).strip("-")[:24].strip("-") or "project"
    return f"{prefix}-{slug}-{canonical_hash(seed)[:6]}"
