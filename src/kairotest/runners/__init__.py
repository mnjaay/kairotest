"""Runners execute suites in priority order and return one result per test
name. Only Robot Framework is provided for now; another runner must expose
the same ``run`` method, and raise RunnerError when it could not execute the
tests at all."""

from .infrastructure import is_infrastructure_error  # noqa: F401
from .robot import RobotRunner, RunnerError, TestResult  # noqa: F401
