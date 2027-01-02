# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.3.0] - 2027-01-02

### Security
- Resolved variables, secrets included, are no longer written to `.kairotest/runs/<timestamp>/variables.yaml`: they are passed to Robot in memory. The files left by previous versions are deleted at the next campaign. If those folders were shared or archived (CI artifacts), rotate the secrets.

### Changed
- New `ERROR` status for tests without a verdict: Robot crash, Appium or Playwright process down, test never started or not found in the results. It no longer counts as a failure and does not change the scores.
- The quality gate now also blocks when a critical test is skipped or in error, and when an infrastructure error leaves no test verified.
- The feedback loop, the pass streak and the anomaly history are now specific to each environment. Existing databases are migrated automatically: a learned value is kept in the environments where the test has already failed, the others start again from the expert score.
- `kairotest list` accepts `--env`. Without it, a project with several environments shows the expert scores.
- Custom runners receive the variables as a dictionary instead of a file path, and raise `RunnerError` when they break down.

### Fixed
- A missing `${env:NAME}` variable only blocks the environment that uses it.
- A truncated `output.xml` no longer aborts the campaign.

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
