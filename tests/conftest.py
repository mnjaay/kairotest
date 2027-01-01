import textwrap
from pathlib import Path

import pytest

CONFIG = """
project: {name: Demo, version: "1.0"}
criteria:
  risk:        {weight: 0.5}
  criticality: {weight: 0.3}
  frequency:   {weight: 0.2}
rules:
  absolute_priority: [login]
  critical_threshold: 4.0
  tiebreaker: [risk, anomaly_history]
feedback: {criterion: criticality, increment: 0.5, max: 5, decrement: 0.25, stability_runs: 3, min: 1}
environments:
  local: {type: generic, variables: {EXPECTED: ok}}
  site:  {type: web, base_url: "file:demo/index.html", browser: firefox, headless: false}
  phone:
    type: mobile
    capabilities: {platformName: Android, "appium:appPackage": com.x, "appium:udid": ""}
    variables: {APP_PATH: ""}
"""

ROBOT = """
*** Variables ***
${EXPECTED}    default

*** Test Cases ***
Login
    Should Be Equal    ${EXPECTED}    ok

Payment
    Should Be Equal    ${EXPECTED}    ok

Search
    Fail    deliberate failure
"""

CASES = """
- {name: Login, feature: login, file: tests/suite.robot,
   criteria: {risk: 2, criticality: 2, frequency: 2}}
- {name: Payment, feature: payment, file: tests/suite.robot,
   criteria: {risk: 5, criticality: 4, frequency: 3}}
- {name: Search, feature: search, file: tests/suite.robot,
   criteria: {risk: 3, criticality: 3, frequency: 5}}
"""


def write_project(root: Path, config=CONFIG, cases=CASES, robot=ROBOT) -> Path:
    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / "kairotest.yaml").write_text(textwrap.dedent(config), encoding="utf-8")
    (root / "test_cases.yaml").write_text(textwrap.dedent(cases), encoding="utf-8")
    (root / "tests" / "suite.robot").write_text(textwrap.dedent(robot), encoding="utf-8")
    return root


@pytest.fixture
def project_dir(tmp_path, monkeypatch):
    monkeypatch.delenv("KAIROTEST_DB", raising=False)
    return write_project(tmp_path)
