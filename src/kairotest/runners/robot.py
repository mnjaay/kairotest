"""Robot Framework runner (web with Browser/SeleniumLibrary, mobile with AppiumLibrary)."""

from __future__ import annotations

import os
import subprocess
import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Sequence

import yaml

from .variables import ENV_VAR

LISTENER = "kairotest.runners.listener.ConsoleListener"
VARIABLE_FILE = "kairotest.runners.variables"
MAX_LOG_CHARS = 20000


class RunnerError(RuntimeError):
    """The runner broke down: there is no result to learn from."""


@dataclass
class TestResult:
    name: str
    status: str            # PASS / FAIL / SKIP / ERROR (no verdict: infrastructure)
    duration_ms: int = 0
    error: str = ""
    logs: str = ""


class RobotRunner:

    def __init__(self, output_dir: Path, extra_args: Sequence[str] = ()):
        self.output_dir = Path(output_dir)
        self.extra_args = list(extra_args)

    def build_command(self, suites: Sequence[Path], tests: Sequence[str] = ()) -> List[str]:
        cmd = [sys.executable, "-m", "robot",
               "--outputdir", str(self.output_dir),
               "--output", "output.xml",
               "--log", "log.html",
               "--report", "report.html",
               "--xunit", "xunit.xml",
               "--console", "quiet",   # errors and warnings only
               "--listener", LISTENER,
               "--variablefile", VARIABLE_FILE]
        for t in tests:
            cmd += ["--test", t]
        return cmd + self.extra_args + [str(s) for s in suites]

    def run(self, suites: Sequence[Path], variables: Dict[str, Any],
            tests: Sequence[str] = (), cwd: Path = None) -> Dict[str, TestResult]:
        missing = [str(s) for s in suites if not Path(s).exists()]
        if missing:
            raise FileNotFoundError("Test files not found: " + ", ".join(missing))
        self.output_dir.mkdir(parents=True, exist_ok=True)
        output = self.output_dir / "output.xml"
        if output.exists():
            output.unlink()   # never read the results of a previous campaign

        # Force UTF-8 in the Robot process (Windows defaults to cp1252)
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        env[ENV_VAR] = yaml.safe_dump(variables, allow_unicode=True, sort_keys=False)
        try:
            proc = subprocess.Popen(
                self.build_command(suites, tests), cwd=cwd, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
            )
        except OSError as e:
            raise RunnerError(f"Robot Framework could not be started: {e}") from e
        last_lines = deque(maxlen=5)
        for line in proc.stdout:
            print(line.rstrip(), flush=True)
            if line.strip():
                last_lines.append(line.strip())
        proc.wait()

        from robot.errors import DataError
        try:
            return parse_output(output)
        except (FileNotFoundError, DataError) as e:   # no output, or truncated by a crash
            raise RunnerError(
                f"Robot Framework stopped without usable results (exit code {proc.returncode}): "
                + (" | ".join(last_lines) or str(e))) from e


def parse_output(path: Path) -> Dict[str, TestResult]:
    """Read output.xml with Robot's own API (independent of the file format version)."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"{path} not found")
    from robot.api import ExecutionResult, ResultVisitor

    results: Dict[str, TestResult] = {}

    class Collector(ResultVisitor):
        def __init__(self):
            self.current = None
            self.lines: List[str] = []

        def start_test(self, test):
            self.current, self.lines = test, []

        def visit_message(self, msg):
            if self.current is not None and not msg.html and msg.level in ("INFO", "WARN", "FAIL", "ERROR"):
                self.lines.append(f"[{msg.level}] {msg.message}")

        def end_test(self, test):
            elapsed = getattr(test, "elapsed_time", None)   # RF 7: timedelta
            duration = (int(elapsed.total_seconds() * 1000) if elapsed is not None
                        else int(getattr(test, "elapsedtime", 0)))   # RF 6: ms
            # Robot marks as FAIL the tests it never started after a fatal stop
            not_run = test.status == "FAIL" and "robot:exit" in test.tags
            results[test.name] = TestResult(
                name=test.name,
                status="ERROR" if not_run else test.status,
                duration_ms=max(0, duration),
                error=test.message if test.status != "PASS" else "",
                logs="\n".join(self.lines)[:MAX_LOG_CHARS],
            )
            self.current = None

    ExecutionResult(str(path)).visit(Collector())
    return results
