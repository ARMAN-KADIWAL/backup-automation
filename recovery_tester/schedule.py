"""Print ready-to-use daily schedule commands.

The project itself stays a simple CLI; the operating system scheduler runs
it every day.  This helper prints the exact cron line (Linux) and Task
Scheduler command (Windows) for a daily backup plus retention cleanup.
"""

from __future__ import annotations

from pathlib import Path

from .exceptions import OperationalError


def schedule_commands(source_db: Path, artifacts_dir: Path, hour: int = 2, minute: int = 0, keep: int = 7) -> dict[str, str]:
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise OperationalError("hour must be 0-23 and minute must be 0-59")
    if keep < 1:
        raise OperationalError("keep must be at least 1")

    backup_cmd = f"python -m recovery_tester backup {source_db} --artifacts-dir {artifacts_dir}"
    cleanup_cmd = f"python -m recovery_tester cleanup --keep {keep} --artifacts-dir {artifacts_dir}"
    return {
        "cron": f"{minute} {hour} * * * {backup_cmd} && {cleanup_cmd}",
        "windows_task_scheduler": (
            f'schtasks /Create /SC DAILY /ST {hour:02d}:{minute:02d} /TN "BackupRecoveryTester" '
            f'/TR "cmd /c {backup_cmd} && {cleanup_cmd}"'
        ),
    }
