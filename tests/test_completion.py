from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from recovery_tester.backup import create_backup
from recovery_tester.exceptions import OperationalError
from recovery_tester.retention import cleanup_backups, list_backups
from recovery_tester.sample_data import create_sample_database
from recovery_tester.verify import restore_and_verify


def _make_run(root: Path, name: str) -> Path:
    source = root / f"{name}-source.sqlite"
    create_sample_database(source, order_count=10, seed=1)
    run_dir = root / "artifacts" / name
    create_backup(source, run_dir / "backup.sqlite", backup_id=name)
    return run_dir


def test_list_and_cleanup_keeps_newest(tmp_path: Path) -> None:
    for name in ("backup-1", "backup-2", "backup-3"):
        _make_run(tmp_path, name)

    runs = list_backups(tmp_path / "artifacts")
    assert len(runs) == 3

    dry = cleanup_backups(tmp_path / "artifacts", keep=1, dry_run=True)
    assert len(dry["removed"]) == 2
    assert len(list_backups(tmp_path / "artifacts")) == 3  # dry run deletes nothing

    summary = cleanup_backups(tmp_path / "artifacts", keep=1)
    assert len(summary["kept"]) == 1
    assert len(summary["removed"]) == 2
    assert len(list_backups(tmp_path / "artifacts")) == 1


def test_cleanup_rejects_negative_keep(tmp_path: Path) -> None:
    with pytest.raises(OperationalError):
        cleanup_backups(tmp_path, keep=-1)


def test_generic_database_without_sample_tables_verifies(tmp_path: Path) -> None:
    source = tmp_path / "notes.sqlite"
    conn = sqlite3.connect(source)
    try:
        conn.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, text TEXT)")
        conn.executemany("INSERT INTO notes VALUES (?, ?)", [(1, "hello"), (2, "world")])
        conn.commit()
    finally:
        conn.close()

    backup, manifest, _ = create_backup(source, tmp_path / "backup.sqlite", backup_id="notes")
    result = restore_and_verify(backup, manifest, tmp_path / "restore")
    assert result["overall_ok"] is True


def test_invalid_source_file_fails_cleanly(tmp_path: Path) -> None:
    bad = tmp_path / "not-a-db.txt"
    bad.write_text("this is not sqlite", encoding="utf-8")
    destination = tmp_path / "backup.sqlite"
    with pytest.raises(OperationalError):
        create_backup(bad, destination, backup_id="bad")
    assert not destination.exists()  # no partial backup left behind
