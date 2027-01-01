# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2027-01-01

### Added
- Every campaign now also writes a PDF report (`reports/campaign_<timestamp>.pdf`) next to the HTML one: summary, quality gate, tests in priority order with errors and score adjustments. `reportlab` is now a dependency.
- The end-of-campaign summary prints the paths of both reports.

## [0.1.1] - 2027-01-01

### Fixed
- Live console output showed `✗` for skipped tests; they now show `-`.
- The live console listener no longer crashes on consoles without UTF-8 support (e.g. cp1252 on Windows).

### Documentation
- Installation now explains how to create and activate a virtual environment (PowerShell, cmd, Linux/macOS), with troubleshooting for "kairotest is not recognized" and the PowerShell execution policy.
- `kairotest init` is documented as meant for an empty directory.

## [0.1.0] - 2027-01-01

### Added
- AHP-style weighted scoring with user-defined criteria, absolute priorities and tiebreakers.
- Feedback loop: the feedback criterion rises after a failure and falls after consecutive passes, never below the expert's initial score.
- Quality gate based on the critical threshold (exit code 1 when blocking).
- Robot Framework runner for web (Browser/Playwright), mobile (AppiumLibrary) and generic environments.
- Per-project SQLite history: test cases, executions, anomalies, campaigns, score changes.
- Self-contained HTML campaign report.
- `kairotest` CLI: `init`, `sync`, `list`, `run`, `history`.
- Web and mobile project templates (the web template runs out of the box against a local demo page).
- French configuration keys accepted as aliases.
