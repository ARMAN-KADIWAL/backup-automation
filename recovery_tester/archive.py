"""Portable ZIP export/import for a backup run.

Export packs ``backup.sqlite`` + ``backup.manifest.json`` into one ZIP file
that can be copied to a pendrive or another machine.  Import unpacks it and
verifies the checksum against the manifest before trusting it, so a damaged
archive is rejected instead of silently restored.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from .exceptions import OperationalError
from .verify import verify_backup_only

BACKUP_NAME = "backup.sqlite"
MANIFEST_NAME = "backup.manifest.json"


def export_backup(run_dir: Path, archive_path: Path) -> Path:
    backup_file = run_dir / BACKUP_NAME
    manifest_file = run_dir / MANIFEST_NAME
    if not backup_file.is_file() or not manifest_file.is_file():
        raise OperationalError(f"Backup run not found or incomplete: {run_dir}")
    if archive_path.exists():
        raise OperationalError(f"Archive already exists: {archive_path}")

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(backup_file, arcname=BACKUP_NAME)
        archive.write(manifest_file, arcname=MANIFEST_NAME)
    return archive_path


def import_backup(archive_path: Path, destination_dir: Path) -> tuple[Path, Path]:
    if not archive_path.is_file():
        raise OperationalError(f"Archive not found: {archive_path}")
    if destination_dir.exists() and any(destination_dir.iterdir()):
        raise OperationalError(f"Import destination is not empty: {destination_dir}")

    destination_dir.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(archive_path) as archive:
            names = set(archive.namelist())
            missing = {BACKUP_NAME, MANIFEST_NAME} - names
            if missing:
                raise OperationalError(f"Archive is missing: {', '.join(sorted(missing))}")
            # Extract only the two expected files, never arbitrary paths.
            for name in (BACKUP_NAME, MANIFEST_NAME):
                target = destination_dir / name
                target.write_bytes(archive.read(name))
    except zipfile.BadZipFile as err:
        raise OperationalError(f"Not a valid ZIP archive: {archive_path}") from err

    backup_file = destination_dir / BACKUP_NAME
    manifest_file = destination_dir / MANIFEST_NAME
    result = verify_backup_only(backup_file, manifest_file)
    if not result["overall_ok"]:
        raise OperationalError("Imported backup failed checksum verification; archive may be damaged")
    return backup_file, manifest_file
