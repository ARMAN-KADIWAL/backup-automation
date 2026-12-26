"""Backup listing and retention cleanup.

A backup run is any directory under the artifacts root that contains a
``backup.sqlite`` file together with its ``backup.manifest.json``.  Retention
cleanup keeps the newest N runs and deletes the older ones, so scheduled
backups do not fill the disk forever.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from .exceptions import OperationalError


def _run_info(run_dir: Path) -> dict[str, Any] | None:
    backup_file = run_dir / "backup.sqlite"
    manifest_file = run_dir / "backup.manifest.json"
    if not backup_file.is_file() or not manifest_file.is_file():
        return None

    created_at = ""
    backup_id = run_dir.name
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        if isinstance(manifest, dict):
            created_at = str(manifest.get("created_at_utc", ""))
            backup_id = str(manifest.get("backup_id", backup_id))
    except (OSError, json.JSONDecodeError):
        # A broken manifest should not hide the backup from listing/cleanup.
        pass

    return {
        "run_dir": run_dir,
        "backup_id": backup_id,
        "created_at_utc": created_at,
        "backup_file": backup_file,
        "manifest_file": manifest_file,
        "size_bytes": backup_file.stat().st_size,
        # Manifest creation time is the reliable ordering key; fall back to
        # the backup file modification time for very old runs.
        "sort_key": created_at or str(backup_file.stat().st_mtime),
    }


def list_backups(artifacts_root: Path) -> list[dict[str, Any]]:
    """Return backup runs under *artifacts_root*, newest first."""
    if not artifacts_root.exists():
        return []
    if not artifacts_root.is_dir():
        raise OperationalError(f"Artifacts path is not a directory: {artifacts_root}")

    runs = []
    for child in artifacts_root.iterdir():
        if child.is_dir():
            info = _run_info(child)
            if info is not None:
                runs.append(info)
    runs.sort(key=lambda item: item["sort_key"], reverse=True)
    return runs


def cleanup_backups(artifacts_root: Path, keep: int, dry_run: bool = False) -> dict[str, Any]:
    """Delete all but the newest *keep* backup runs.

    Returns a summary with the runs kept and the runs removed (or that would
    be removed when *dry_run* is true).  Only directories that look like
    backup runs are ever touched.
    """
    if keep < 0:
        raise OperationalError("keep must be zero or greater")

    runs = list_backups(artifacts_root)
    kept = runs[:keep]
    removed = runs[keep:]

    if not dry_run:
        for info in removed:
            shutil.rmtree(info["run_dir"])

    return {
        "artifacts_root": str(artifacts_root),
        "keep": keep,
        "dry_run": dry_run,
        "kept": [str(info["run_dir"]) for info in kept],
        "removed": [str(info["run_dir"]) for info in removed],
        "removed_bytes": sum(int(info["size_bytes"]) for info in removed),
    }
