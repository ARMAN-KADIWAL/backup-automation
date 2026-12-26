from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from recovery_tester.archive import export_backup, import_backup
from recovery_tester.backup import create_backup
from recovery_tester.exceptions import OperationalError
from recovery_tester.sample_data import create_sample_database
from recovery_tester.schedule import schedule_commands


def _run_dir(tmp_path: Path) -> Path:
    source = tmp_path / "source.sqlite"
    create_sample_database(source, order_count=20, seed=5)
    run_dir = tmp_path / "artifacts" / "backup-1"
    create_backup(source, run_dir / "backup.sqlite", backup_id="backup-1")
    return run_dir


def test_export_import_roundtrip(tmp_path: Path) -> None:
    run_dir = _run_dir(tmp_path)
    archive = export_backup(run_dir, tmp_path / "backup.zip")
    backup_file, manifest_file = import_backup(archive, tmp_path / "imported")
    assert backup_file.exists() and manifest_file.exists()


def test_import_rejects_damaged_archive(tmp_path: Path) -> None:
    run_dir = _run_dir(tmp_path)
    archive = export_backup(run_dir, tmp_path / "backup.zip")
    raw = bytearray(archive.read_bytes())
    raw[len(raw) // 2] ^= 0xFF
    archive.write_bytes(bytes(raw))
    with pytest.raises(OperationalError):
        import_backup(archive, tmp_path / "imported")


def test_schedule_commands() -> None:
    commands = schedule_commands(Path("app.sqlite"), Path("artifacts"), hour=2, minute=30, keep=7)
    assert commands["cron"].startswith("30 2 * * *")
    assert "cleanup --keep 7" in commands["cron"]
    assert "schtasks" in commands["windows_task_scheduler"]
    with pytest.raises(OperationalError):
        schedule_commands(Path("app.sqlite"), Path("artifacts"), hour=25)


def test_cli_restore_export_import_schedule(tmp_path: Path) -> None:
    run_dir = _run_dir(tmp_path)
    target = tmp_path / "restored.sqlite"
    restore_cmd = [
        sys.executable, "-m", "recovery_tester", "restore",
        str(run_dir / "backup.sqlite"), str(run_dir / "backup.manifest.json"), str(target),
        "--artifacts-dir", str(tmp_path / "art"),
    ]
    restore = subprocess.run(restore_cmd, check=False, capture_output=True, text=True)
    assert restore.returncode == 0, restore.stderr
    assert target.exists()

    again = subprocess.run(restore_cmd, check=False, capture_output=True, text=True)
    assert again.returncode == 2  # refuses to overwrite without --force

    schedule = subprocess.run(
        [sys.executable, "-m", "recovery_tester", "schedule", "app.sqlite"],
        check=False, capture_output=True, text=True,
    )
    assert schedule.returncode == 0
    assert "cron" in schedule.stdout
