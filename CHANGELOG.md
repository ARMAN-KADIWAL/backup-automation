# Changelog

## 1.0.0 - 2026-12-26
- Backup listing and retention cleanup (`list-backups`, `cleanup --keep N --dry-run`)
- Real restore command: verifies first, refuses overwrite without `--force`
- Portable ZIP export/import with checksum verification on import
- Daily schedule helper printing cron and Windows Task Scheduler commands
- Verification now works for any SQLite database, not only the sample tables
- Invalid source files fail cleanly with no partial backup left behind
- Manifest tables missing from the restored DB are now detected
- MIT license, contributing guide, and expanded test suite (17 tests)

## 0.1.0
- Sample database generation, SQLite backup with manifest, restore verification
- JSON and HTML reports, failure demo, Docker, GitHub Actions CI
