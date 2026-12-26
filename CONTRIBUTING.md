# Contributing

Thanks for your interest in Backup Recovery Tester.

## Setup
```bash
git clone https://github.com/ARMAN-KADIWAL/backup-automation.git
cd backup-automation
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
```

## Before opening a pull request
```bash
ruff check .
pytest
python -m recovery_tester demo --artifacts-dir artifacts
```
All three must pass. Keep changes small, add a test for new behaviour, and
explain in the pull request what changed and why.
