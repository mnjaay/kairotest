"""Runners execute suites in priority order and return one result per test
name. Only Robot Framework is provided for now; another runner must expose
the same ``run`` method."""

from .robot import RobotRunner, TestResult  # noqa: F401
