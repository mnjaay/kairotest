"""Campaign orchestrator: sync, prioritize, execute, feedback loop,
quality gate, history and report."""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .config import ProjectConfig
from .db import Database, TestCase
from .priority import PriorityEngine
from .report import write_html_report
from .report_pdf import write_pdf_report
from .runners import RobotRunner, TestResult
from .targets import robot_variables, write_variable_file

WORK_DIR = ".kairotest"


@dataclass
class CaseOutcome:
    case: TestCase
    status: str
    duration_ms: int
    error: str
    score_campaign: float     # score the test was prioritized with
    adjustment: dict


@dataclass
class Gate:
    threshold: float
    blocking: bool
    critical: List[tuple] = field(default_factory=list)
    non_critical: List[tuple] = field(default_factory=list)


@dataclass
class CampaignResult:
    campaign_id: int
    environment: str
    outcomes: List[CaseOutcome]
    gate: Gate
    duration_s: int
    report_path: Optional[Path]
    output_dir: Path
    pdf_path: Optional[Path] = None

    @property
    def nb_pass(self):
        return sum(o.status == "PASS" for o in self.outcomes)

    @property
    def nb_fail(self):
        return sum(o.status == "FAIL" for o in self.outcomes)


def open_project_db(project: ProjectConfig):
    db = Database(project.database)
    engine = PriorityEngine(project, db)
    return db, engine


def sync(project: ProjectConfig, db: Database, engine: PriorityEngine) -> dict:
    return db.sync_cases(project.test_cases, engine.score)


def evaluate_gate(outcomes: List[CaseOutcome], threshold: float) -> Gate:
    """Blocking when a test whose campaign score reaches the critical threshold
    fails; other failures are reported without blocking."""
    failed = [o for o in outcomes if o.status == "FAIL"]
    critical = [(o.case.name, o.score_campaign) for o in failed if o.score_campaign >= threshold]
    others = [(o.case.name, o.score_campaign) for o in failed if o.score_campaign < threshold]
    return Gate(threshold=threshold, blocking=bool(critical), critical=critical, non_critical=others)


def _run_hooks(commands: List[str], cwd: Path, label: str):
    for cmd in commands:
        print(f"   [{label}] {cmd}")
        proc = subprocess.run(cmd, shell=True, cwd=cwd)
        if proc.returncode != 0:
            print(f"   [{label}] exit code {proc.returncode} (ignored)")


def run_campaign(project: ProjectConfig, env_name: str, feature: Optional[str] = None,
                 runner=None, dry_run: bool = False) -> Optional[CampaignResult]:
    env = project.environment(env_name)
    db, engine = open_project_db(project)
    sync(project, db, engine)

    cases = db.active_cases(feature)
    if not cases:
        raise ValueError("No active test case" + (f" for feature '{feature}'" if feature else ""))
    ordered = engine.prioritize(cases)
    _header(f"CAMPAIGN {project.name} — environment {env.name} ({env.type})")
    print_order(ordered, project.critical_threshold)
    if dry_run:
        return None

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = project.root / WORK_DIR / "runs" / stamp
    var_file = write_variable_file(robot_variables(project, env), output_dir / "variables.yaml")

    # Suites in priority order (each file runs once)
    suites: List[Path] = []
    for c in ordered:
        p = (project.root / c.file).resolve()
        if p not in suites:
            suites.append(p)

    runner = runner or RobotRunner(output_dir, project.runner_args)
    print("\n   Execution:")
    start = time.time()
    try:
        _run_hooks(env.before, project.root, "before")
        results = runner.run(suites, var_file, tests=[c.name for c in ordered], cwd=project.root)
    finally:
        _run_hooks(env.after, project.root, "after")
    duration = int(time.time() - start)
    campaign_id = db.start_campaign(env.name)   # after execution: no orphan campaign on crash

    outcomes: List[CaseOutcome] = []
    for case in ordered:
        res = results.get(case.name) or TestResult(
            case.name, "FAIL", error="Test not found in Robot results "
                                     "(name differs from 'name' in test_cases.yaml?)")
        if res.status == "SKIP":
            adj = {"type": "none", "reason": "test skipped",
                   "score_before": case.score, "score_after": case.score}
        else:
            adj = engine.adjust(case, failed=res.status != "PASS")
        db.save_execution(campaign_id, case.id, env.name, res.status, res.duration_ms,
                          res.error, res.logs,
                          severity="critical" if engine.is_critical(case.score) else "major")
        outcomes.append(CaseOutcome(case, res.status, res.duration_ms, res.error,
                                    case.score, adj))

    gate = evaluate_gate(outcomes, project.critical_threshold)
    result = CampaignResult(campaign_id, env.name, outcomes, gate, duration, None, output_dir)
    result.report_path = write_html_report(project, result,
                                           project.reports_dir / f"campaign_{stamp}.html")
    try:
        result.pdf_path = write_pdf_report(project, result,
                                           project.reports_dir / f"campaign_{stamp}.pdf")
    except Exception as e:   # the campaign results must never be lost because of the PDF
        print(f"   [warning] PDF report not generated: {e}")
    db.finish_campaign(campaign_id, duration, len(outcomes), result.nb_pass, result.nb_fail,
                       gate.blocking, str(result.report_path))
    print_summary(result)
    return result


# ---------- console output ----------

def _header(msg: str):
    print("\n" + "=" * 64 + f"\n   {msg}\n" + "=" * 64)


def print_order(cases: List[TestCase], threshold: float):
    print("\n   Execution order:")
    for i, c in enumerate(cases, 1):
        flag = "  ⚠ CRITICAL" if c.score >= threshold else ""
        print(f"   {i:2}. [{c.score:.4f}] {c.name} ({c.feature}){flag}")


def print_summary(result: CampaignResult):
    print("\n   Results and adjustments:")
    for o in result.outcomes:
        icon = {"PASS": "✓", "SKIP": "-"}.get(o.status, "✗")
        a = o.adjustment
        score = (f"{a['score_before']} → {a['score_after']}"
                 if a["score_after"] != a["score_before"] else f"{a['score_after']}")
        print(f"   {icon} {o.case.name:<30} {o.status:<4} {o.duration_ms:>7} ms  score {score}")
        print(f"       {a['reason']}")
        if o.status == "FAIL" and o.error:
            print(f"       → {o.error[:160]}")
    g = result.gate
    print(f"\n   QUALITY GATE (critical threshold {g.threshold})")
    for name, score in g.critical:
        print(f"   ✗ BLOCKING      {name} (score {score})")
    for name, score in g.non_critical:
        print(f"   ! non-blocking  {name} (score {score})")
    print("   → FAILED: a critical test failed" if g.blocking
          else "   → PASSED: no critical test failed")
    _header(f"{result.nb_pass}/{len(result.outcomes)} passed in {result.duration_s}s")
    print(f"   HTML report  : {result.report_path}")
    if result.pdf_path:
        print(f"   PDF report   : {result.pdf_path}")
    print(f"   Robot outputs: {result.output_dir}")
