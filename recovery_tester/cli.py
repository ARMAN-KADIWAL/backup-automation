from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .archive import export_backup, import_backup
from .backup import create_backup
from .demo import run_demo
from .exceptions import OperationalError
from .reporting import write_reports
from .retention import cleanup_backups, list_backups
from .sample_data import create_sample_database
from .schedule import schedule_commands
from .utils import ensure_dir, new_run_id
from .verify import restore_and_verify, restore_backup, verify_backup_only

EXIT_OK = 0
EXIT_VERIFY_FAILED = 1
EXIT_USAGE_OR_OPERATIONAL = 2


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--artifacts-dir", default="artifacts", help="Base directory for generated artifacts.")


def cmd_create_sample(args: argparse.Namespace) -> int:
    db_path = Path(args.db_path)
    create_sample_database(db_path, order_count=args.orders, seed=args.seed)
    print(f"Sample database created: {db_path.resolve()}")
    return EXIT_OK


def cmd_backup(args: argparse.Namespace) -> int:
    run_id = args.run_id or f"backup-{new_run_id()}"
    run_dir = ensure_dir(Path(args.artifacts_dir) / run_id)
    backup_path, manifest_path, _ = create_backup(Path(args.source_db), run_dir / "backup.sqlite", backup_id=run_id)
    print(f"Backup file: {backup_path.resolve()}")
    print(f"Manifest file: {manifest_path.resolve()}")
    return EXIT_OK


def cmd_verify(args: argparse.Namespace) -> int:
    run_id = args.run_id or f"verify-{new_run_id()}"
    run_dir = ensure_dir(Path(args.artifacts_dir) / run_id)
    result = verify_backup_only(Path(args.backup), Path(args.manifest))
    result["run_id"] = run_id
    json_report, html_report = write_reports(result, run_dir, "verify_report")
    print(f"JSON report: {json_report.resolve()}")
    print(f"HTML report: {html_report.resolve()}")
    return EXIT_OK if result["overall_ok"] else EXIT_VERIFY_FAILED


def cmd_restore_check(args: argparse.Namespace) -> int:
    run_id = args.run_id or f"restore-{new_run_id()}"
    run_dir = ensure_dir(Path(args.artifacts_dir) / run_id)
    result = restore_and_verify(Path(args.backup), Path(args.manifest), run_dir / "restore", timeout_seconds=args.timeout)
    result["run_id"] = run_id
    json_report, html_report = write_reports(result, run_dir, "restore_report")
    print(f"JSON report: {json_report.resolve()}")
    print(f"HTML report: {html_report.resolve()}")
    print(f"Restored DB: {(run_dir / 'restore' / 'restored.sqlite').resolve()}")
    return EXIT_OK if result["overall_ok"] else EXIT_VERIFY_FAILED


def cmd_restore(args: argparse.Namespace) -> int:
    target = Path(args.target)
    if target.exists() and not args.force:
        print(f"ERROR: target already exists (use --force to replace): {target}", file=sys.stderr)
        return EXIT_USAGE_OR_OPERATIONAL
    # Verify first; only a healthy backup may replace a real database.
    check_dir = Path(args.artifacts_dir) / f"restore-{new_run_id()}" / "restore"
    result = restore_and_verify(Path(args.backup), Path(args.manifest), check_dir, timeout_seconds=args.timeout)
    if not result["overall_ok"]:
        print("ERROR: backup verification failed, restore cancelled.", file=sys.stderr)
        return EXIT_VERIFY_FAILED
    if target.exists():
        target.unlink()
    restore_backup(Path(args.backup), target, timeout_seconds=args.timeout)
    print(f"Restored database: {target.resolve()}")
    return EXIT_OK


def cmd_export(args: argparse.Namespace) -> int:
    archive = export_backup(Path(args.run_dir), Path(args.archive))
    print(f"Archive created: {archive.resolve()}")
    return EXIT_OK


def cmd_import(args: argparse.Namespace) -> int:
    backup_file, manifest_file = import_backup(Path(args.archive), Path(args.destination))
    print(f"Imported backup: {backup_file.resolve()}")
    print(f"Imported manifest: {manifest_file.resolve()}")
    return EXIT_OK


def cmd_schedule(args: argparse.Namespace) -> int:
    commands = schedule_commands(Path(args.source_db), Path(args.artifacts_dir), hour=args.hour, minute=args.minute, keep=args.keep)
    print("Linux cron line (add with: crontab -e):")
    print(commands["cron"])
    print()
    print("Windows Task Scheduler command (run in PowerShell/CMD):")
    print(commands["windows_task_scheduler"])
    return EXIT_OK


def cmd_list_backups(args: argparse.Namespace) -> int:
    runs = list_backups(Path(args.artifacts_dir))
    if not runs:
        print("No backups found.")
        return EXIT_OK
    for info in runs:
        print(f"{info['backup_id']}  {info['created_at_utc']}  {info['size_bytes']} bytes  {info['run_dir'].resolve()}")
    return EXIT_OK


def cmd_cleanup(args: argparse.Namespace) -> int:
    summary = cleanup_backups(Path(args.artifacts_dir), keep=args.keep, dry_run=args.dry_run)
    action = "Would remove" if args.dry_run else "Removed"
    print(f"Kept {len(summary['kept'])} backup(s).")
    print(f"{action} {len(summary['removed'])} old backup(s), {summary['removed_bytes']} bytes.")
    for path in summary["removed"]:
        print(f"  {path}")
    return EXIT_OK


def cmd_demo(args: argparse.Namespace) -> int:
    report, run_dir = run_demo(Path(args.artifacts_dir), orders=args.orders, seed=args.seed)
    json_report, html_report = write_reports(report, run_dir, "demo_report")
    print(f"Demo run directory: {run_dir.resolve()}")
    print(f"JSON report: {json_report.resolve()}")
    print(f"HTML report: {html_report.resolve()}")
    return EXIT_OK if report["overall_ok"] else EXIT_VERIFY_FAILED


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m recovery_tester", description="Backup Recovery Tester CLI")
    parser.add_argument("--version", action="version", version=f"backup-recovery-tester {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sample = sub.add_parser("create-sample", help="Create deterministic sample SQLite database")
    sample.add_argument("db_path", help="Path to output SQLite database")
    sample.add_argument("--orders", type=int, default=1000, help="Number of orders to generate")
    sample.add_argument("--seed", type=int, default=42, help="Deterministic random seed")
    sample.set_defaults(handler=cmd_create_sample)

    backup = sub.add_parser("backup", help="Create a consistent SQLite backup and manifest")
    backup.add_argument("source_db", help="Path to source SQLite database")
    backup.add_argument("--run-id", help="Optional run identifier")
    _add_common(backup)
    backup.set_defaults(handler=cmd_backup)

    verify = sub.add_parser("verify", help="Verify backup checksum and manifest consistency")
    verify.add_argument("backup", help="Path to backup SQLite file")
    verify.add_argument("manifest", help="Path to manifest JSON")
    verify.add_argument("--run-id", help="Optional run identifier")
    _add_common(verify)
    verify.set_defaults(handler=cmd_verify)

    restore = sub.add_parser("restore-check", help="Restore backup into isolated directory and run full verification")
    restore.add_argument("backup", help="Path to backup SQLite file")
    restore.add_argument("manifest", help="Path to manifest JSON")
    restore.add_argument("--timeout", type=float, default=5.0, help="SQLite operation timeout in seconds")
    restore.add_argument("--run-id", help="Optional run identifier")
    _add_common(restore)
    restore.set_defaults(handler=cmd_restore_check)

    restore = sub.add_parser("restore", help="Verify a backup, then restore it to a target database path")
    restore.add_argument("backup", help="Path to backup SQLite file")
    restore.add_argument("manifest", help="Path to manifest JSON")
    restore.add_argument("target", help="Where the restored database should be written")
    restore.add_argument("--force", action="store_true", help="Replace the target if it already exists")
    restore.add_argument("--timeout", type=float, default=5.0, help="SQLite operation timeout in seconds")
    _add_common(restore)
    restore.set_defaults(handler=cmd_restore)

    export = sub.add_parser("export", help="Pack a backup run into one portable ZIP archive")
    export.add_argument("run_dir", help="Backup run directory containing backup.sqlite and backup.manifest.json")
    export.add_argument("archive", help="Output ZIP file path")
    export.set_defaults(handler=cmd_export)

    importing = sub.add_parser("import", help="Unpack a ZIP archive and verify its checksum")
    importing.add_argument("archive", help="ZIP archive created by the export command")
    importing.add_argument("destination", help="Empty directory to import into")
    importing.set_defaults(handler=cmd_import)

    schedule = sub.add_parser("schedule", help="Print daily cron / Task Scheduler commands")
    schedule.add_argument("source_db", help="Path to source SQLite database")
    schedule.add_argument("--hour", type=int, default=2, help="Hour of day to run (0-23)")
    schedule.add_argument("--minute", type=int, default=0, help="Minute of hour to run (0-59)")
    schedule.add_argument("--keep", type=int, default=7, help="Backups to keep after cleanup")
    _add_common(schedule)
    schedule.set_defaults(handler=cmd_schedule)

    listing = sub.add_parser("list-backups", help="List backup runs, newest first")
    _add_common(listing)
    listing.set_defaults(handler=cmd_list_backups)

    cleanup = sub.add_parser("cleanup", help="Delete old backup runs, keeping the newest ones")
    cleanup.add_argument("--keep", type=int, default=5, help="How many newest backups to keep")
    cleanup.add_argument("--dry-run", action="store_true", help="Show what would be deleted without deleting")
    _add_common(cleanup)
    cleanup.set_defaults(handler=cmd_cleanup)

    demo = sub.add_parser("demo", help="Run healthy and failure-detection scenarios")
    demo.add_argument("--orders", type=int, default=1000, help="Number of sample orders")
    demo.add_argument("--seed", type=int, default=42, help="Deterministic random seed")
    _add_common(demo)
    demo.set_defaults(handler=cmd_demo)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except OperationalError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return EXIT_USAGE_OR_OPERATIONAL


if __name__ == "__main__":
    raise SystemExit(main())
