# Kairotest

**Run the right tests first.** Kairotest turns a Robot Framework suite into risk-based test campaigns that reprioritize themselves after every run, for web apps (Browser / Playwright) and mobile apps (Appium) alike.

*Kairos* is the Greek word for "the right moment": the idea is to run each test when it matters most.

🇫🇷 [Guide en français](docs/guide-fr.md)

## How it works

For every campaign, Kairotest:

1. **Scores** each test case with a weighted sum (AHP-style) of criteria you define: business risk, criticality, usage frequency, or anything else.
2. **Runs** the tests in priority order: absolute-priority features first (login, for example), then by descending score.
3. **Learns** from the results (feedback loop). A failure raises the test's feedback criterion. Several consecutive passes lower it again, but never below the expert's initial score. Each environment learns separately: a failure in dev does not change the order in staging. Skipped tests and infrastructure errors teach nothing.
4. **Gates** the build. The quality gate blocks (exit code 1) unless every selected test whose score reaches the critical threshold passes: a critical test that is skipped or hit by an infrastructure error also blocks. It blocks too when an infrastructure error leaves no test verified. Other failures are reported without blocking.
5. **Records** everything in a per-project SQLite history and writes a self-contained HTML report and a printable PDF report (in `reports/`).

## Install

Install Kairotest in a virtual environment, and **activate it in every new terminal** before using the `kairotest` and `rfbrowser` commands:

```bash
python -m venv .venv
source .venv/bin/activate         # Windows PowerShell: .venv\Scripts\Activate.ps1
                                  # Windows cmd:        .venv\Scripts\activate.bat

pip install "kairotest[web]"      # web projects (Robot Framework Browser)
rfbrowser init chromium           # download the Playwright browser

pip install "kairotest[mobile]"   # mobile projects (AppiumLibrary)
```

Requires Python 3.10+. The web extra also needs Node.js, as required by Robot Framework Browser.

> **"kairotest is not recognized" / "command not found"?** The virtual environment is not active in this terminal: activate it again (see above). Without activation, you can call the commands through their path (`.venv\Scripts\kairotest list` on Windows, `.venv/bin/kairotest list` elsewhere), or use `python -m kairotest`.
>
> **Windows: "running scripts is disabled on this system"** when activating in PowerShell? Allow local scripts once for your account: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Quick start

```bash
kairotest init web my-project     # or: kairotest init mobile my-project
cd my-project
kairotest list                    # current priority order
kairotest run --env demo          # run a campaign (the web template works out of the box)
kairotest history                 # latest campaigns
```

`kairotest init` creates a new project and is meant for an empty directory. Running it again in an existing project keeps your files but adds the template's example files.

A project contains:

| File | Purpose |
|---|---|
| `kairotest.yaml` | criteria and weights, rules, feedback settings, environments |
| `test_cases.yaml` | one entry per Robot test: name, feature, file, score per criterion |
| `tests/`, `resources/` | your Robot Framework code |

## Configuration

```yaml
criteria:                         # any names, any number; weights must sum to 1.0
  business_risk:          {weight: 0.52, scale: [1, 5]}
  functional_criticality: {weight: 0.28}
  usage_frequency:        {weight: 0.12}
  technical_complexity:   {weight: 0.08}

rules:
  absolute_priority: [login]      # always first, in this order
  critical_threshold: 4.0         # failing test with score >= 4.0 blocks the gate
  tiebreaker: [business_risk, anomaly_history, last_modified]

feedback:
  criterion: functional_criticality
  increment: 0.5                  # after a failure
  decrement: 0.25                 # after `stability_runs` consecutive passes
  stability_runs: 3
  max: 5.0
  min: 1.0

environments:
  staging:
    type: web
    base_url: "${env:STAGING_URL}"    # or file:relative/page.html
    browser: chromium                 # chromium | firefox | webkit
    headless: true
    variables: {USERNAME: "${env:TEST_USER}"}
  android:
    type: mobile
    appium_url: "http://127.0.0.1:4723"
    capabilities: {platformName: Android, appium:automationName: UiAutomator2, appium:appPackage: com.example}
    after_campaign: ["adb shell am force-stop com.example"]
```

```yaml
# test_cases.yaml
- name: Login_Valid               # exact Robot test name
  feature: login
  file: tests/login.robot
  criteria: {business_risk: 5, functional_criticality: 5, usage_frequency: 5, technical_complexity: 2}
```

- `${env:NAME}` and `${env:NAME:-default}` read environment variables, so secrets never live in your configuration files. Kairotest passes the resolved values to Robot in memory and does not write them to disk. Robot's own logs and reports can still show a secret that a keyword logs or that appears in an error message: use the secret support of your library (`Fill Secret` in Browser, for example).
- A missing variable without a default only blocks the environment that uses it.
- French keys (`criteres`, `poids`, `environnements`...) are accepted as aliases.
- Changing a score in `test_cases.yaml` resets that criterion and its floor in every environment. An unchanged score keeps the value learned by the feedback loop. Removing a case deactivates it and keeps its history.

## Variables passed to Robot

| Environment type | Variables |
|---|---|
| all | `KAIROTEST_ENV`, `KAIROTEST_ENV_TYPE`, `KAIROTEST_PROJECT`, plus everything under `variables` |
| `web` | `BASE_URL`, `BROWSER`, `HEADLESS` |
| `mobile` | `REMOTE_URL`, `&{CAPABILITIES}`, and each capability in UPPER_SNAKE_CASE (`appPackage` → `APP_PACKAGE`) |
| `generic` | only `variables` (APIs, desktop, databases... with any Robot library) |

Mobile tests open the app with `Open Application    ${REMOTE_URL}    &{CAPABILITIES}`.

## Test results

| Status | Meaning | Feedback loop | Gate, if the test is critical |
|---|---|---|---|
| `PASS` | the test passed | may lower the score | passes |
| `FAIL` | the test failed | raises the score | blocks |
| `SKIP` | the test was skipped | none | blocks |
| `ERROR` | no verdict: Robot crashed, Appium or the Playwright process is down, the test never started or was not found | none | blocks |

Appium and Playwright breakdowns are recognized from the error message of the test. An unreachable application is a `FAIL`, not an `ERROR`.

## Commands

| Command | Effect |
|---|---|
| `kairotest init web\|mobile [dir]` | create a project from a template |
| `kairotest sync` | align the database with `test_cases.yaml` |
| `kairotest list [-e ENV] [-f feature]` | show the priority order, with the scores learned in `ENV` (expert scores by default when there are several environments) |
| `kairotest run -e ENV [-f feature] [--dry-run] [--no-gate]` | run a campaign |
| `kairotest history [-n 20]` | list the latest campaigns |

Global option: `-p DIR` targets a project without changing directory.

## CI

`kairotest run` exits with **1** when the quality gate blocks, **0** otherwise, and **2** on configuration errors. Each campaign writes its Robot outputs (`output.xml`, `log.html`, `xunit.xml`) to `.kairotest/runs/<timestamp>/`. The JUnit file can be used for GitHub or GitLab test reports.

The feedback loop only makes sense if the history survives between runs. On a self-hosted runner, point `KAIROTEST_DB` at a persistent path.

## Limitations

- Robot Framework is the only runner for now. A generic JUnit runner for pytest, Cypress and similar tools is planned.
- Robot orders execution by file. When several cases share a file, they run in file order, at the position of their highest-priority case.
- SQLite history: run one campaign at a time per project.

## License

[Apache-2.0](LICENSE)
