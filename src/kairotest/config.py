"""Project configuration loading and validation.

A project is a directory containing:
  - kairotest.yaml   : project name, AHP criteria, rules, feedback, environments
  - test_cases.yaml  : test cases, their Robot file and their score per criterion

String values may reference an environment variable:
``${env:NAME}`` or ``${env:NAME:-default}`` (handy for CI secrets).

French keys are accepted as aliases (criteres, poids, environnements...), so
configurations written in French keep working.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

CONFIG_FILE = "kairotest.yaml"
CASES_FILE = "test_cases.yaml"
DB_ENV_VAR = "KAIROTEST_DB"

ENV_TYPES = ("web", "mobile", "generic")

_ENV_REF = re.compile(r"\$\{env:([A-Za-z_][A-Za-z0-9_]*)(?::-(.*?))?\}")

# French alias -> English key, per section
_ALIASES = {
    "root": {"projet": "project", "criteres": "criteria", "regles": "rules",
             "environnements": "environments", "base_de_donnees": "database",
             "rapports": "reports"},
    "project": {"nom": "name"},
    "criterion": {"poids": "weight", "echelle": "scale"},
    "rules": {"priorite_absolue": "absolute_priority", "seuil_critique": "critical_threshold",
              "departage": "tiebreaker"},
    "feedback": {"critere": "criterion", "seuil_stabilite": "stability_runs"},
    "environment": {"navigateur": "browser", "avant_campagne": "before_campaign",
                    "apres_campagne": "after_campaign"},
    "runner": {"arguments": "args"},
    "case": {"nom": "name", "fonctionnalite": "feature", "fichier": "file",
             "criteres": "criteria"},
}
# Special tiebreaker keys
TIEBREAK_ANOMALIES = "anomaly_history"
TIEBREAK_MODIFIED = "last_modified"
_TIEBREAK_ALIASES = {"historique_anomalies": TIEBREAK_ANOMALIES,
                     "date_modification": TIEBREAK_MODIFIED}


class ConfigError(ValueError):
    """Invalid project configuration."""


def _norm(d: Optional[dict], section: str) -> dict:
    """Rename French alias keys to their English equivalent."""
    if not d:
        return {}
    if not isinstance(d, dict):
        raise ConfigError(f"Section '{section}' must be a mapping")
    aliases = _ALIASES.get(section, {})
    out = {}
    for k, v in d.items():
        key = aliases.get(k, k)
        if key in out:
            raise ConfigError(f"Key '{key}' is defined twice (English and French alias)")
        out[key] = v
    return out


def _interpolate(value: Any, missing: Optional[List[str]] = None) -> Any:
    """Recursively replace ${env:NAME} with the environment variable.

    An undefined variable without a default raises a ConfigError, unless a
    ``missing`` list is given: its name is then collected there and the
    reference is left as is."""
    if isinstance(value, str):
        def repl(m):
            name, default = m.group(1), m.group(2)
            if name in os.environ:
                return os.environ[name]
            if default is not None:
                return default
            if missing is None:
                raise ConfigError(f"Missing environment variable: {name}")
            if name not in missing:
                missing.append(name)
            return m.group(0)
        return _ENV_REF.sub(repl, value)
    if isinstance(value, dict):
        return {k: _interpolate(v, missing) for k, v in value.items()}
    if isinstance(value, list):
        return [_interpolate(v, missing) for v in value]
    return value


@dataclass
class Criterion:
    name: str
    weight: float
    description: str = ""
    scale: tuple = (1, 5)


@dataclass
class FeedbackRules:
    criterion: str
    increment: float = 0.5
    max: float = 5.0
    decrement: float = 0.25
    stability_runs: int = 3
    min: float = 1.0


@dataclass
class Environment:
    name: str
    type: str
    variables: Dict[str, Any] = field(default_factory=dict)
    # mobile
    appium_url: str = "http://127.0.0.1:4723"
    capabilities: Dict[str, Any] = field(default_factory=dict)
    # web
    base_url: str = ""
    browser: str = "chromium"
    headless: bool = True
    # shell commands run before / after the campaign
    before: List[str] = field(default_factory=list)
    after: List[str] = field(default_factory=list)
    # undefined ${env:NAME} references: only an error if this environment is used
    missing_vars: List[str] = field(default_factory=list)


@dataclass
class TestCaseDef:
    name: str
    feature: str
    file: str
    criteria: Dict[str, float]
    description: str = ""


@dataclass
class ProjectConfig:
    root: Path
    name: str
    version: str
    criteria: Dict[str, Criterion]
    absolute_priority: List[str]
    critical_threshold: float
    tiebreaker: List[str]
    feedback: FeedbackRules
    environments: Dict[str, Environment]
    database: Path
    reports_dir: Path
    runner_args: List[str]
    test_cases: List[TestCaseDef]

    def environment(self, name: str) -> Environment:
        if name not in self.environments:
            available = ", ".join(self.environments) or "none"
            raise ConfigError(f"Unknown environment '{name}' (available: {available})")
        env = self.environments[name]
        if env.missing_vars:
            raise ConfigError(f"Missing environment variable for environment '{name}': "
                              + ", ".join(env.missing_vars))
        return env


def _require(d: dict, key: str, where: str):
    if key not in d or d[key] is None:
        raise ConfigError(f"Missing required key: {where}.{key}")
    return d[key]


def _parse_criteria(raw: dict) -> Dict[str, Criterion]:
    raw = _norm(raw, "criteria")
    if not raw:
        raise ConfigError("At least one criterion is required in 'criteria'")
    criteria = {}
    for name, c in raw.items():
        c = _norm(c, "criterion")
        criteria[name] = Criterion(
            name=name,
            weight=float(_require(c, "weight", f"criteria.{name}")),
            description=c.get("description", ""),
            scale=tuple(c.get("scale", (1, 5))),
        )
    total = sum(c.weight for c in criteria.values())
    if abs(total - 1.0) > 0.001:
        raise ConfigError(f"Criteria weights must sum to 1.0 (currently {total:g})")
    return criteria


def _parse_environment(name: str, raw: dict) -> Environment:
    missing: List[str] = []
    raw = _norm(_interpolate(raw, missing), "environment")
    env_type = raw.get("type", "generic")
    if env_type not in ENV_TYPES:
        raise ConfigError(
            f"environments.{name}.type must be one of {', '.join(ENV_TYPES)} (got: {env_type})")
    env = Environment(
        name=name,
        type=env_type,
        variables=dict(raw.get("variables") or {}),
        before=list(raw.get("before_campaign") or []),
        after=list(raw.get("after_campaign") or []),
        missing_vars=missing,
    )
    if env_type == "mobile":
        env.appium_url = raw.get("appium_url", env.appium_url)
        env.capabilities = dict(_require(raw, "capabilities", f"environments.{name}"))
    elif env_type == "web":
        env.base_url = _require(raw, "base_url", f"environments.{name}")
        env.browser = raw.get("browser", env.browser)
        env.headless = bool(raw.get("headless", env.headless))
    return env


def _parse_cases(raw: list, criteria: Dict[str, Criterion]) -> List[TestCaseDef]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ConfigError(f"{CASES_FILE} must contain a list of test cases")
    cases, seen = [], set()
    for i, c in enumerate(raw):
        c = _norm(c, "case")
        where = f"{CASES_FILE}[{i}]"
        name = str(_require(c, "name", where))
        if name in seen:
            raise ConfigError(f"Duplicate test case: {name}")
        seen.add(name)
        scores = dict(_require(c, "criteria", where))
        missing = set(criteria) - set(scores)
        unknown = set(scores) - set(criteria)
        if missing:
            raise ConfigError(f"{name}: missing scores for {sorted(missing)}")
        if unknown:
            raise ConfigError(f"{name}: unknown criteria {sorted(unknown)}")
        for crit, val in scores.items():
            lo, hi = criteria[crit].scale
            if not lo <= float(val) <= hi:
                raise ConfigError(f"{name}: {crit}={val} is outside the scale [{lo}, {hi}]")
        cases.append(TestCaseDef(
            name=name,
            feature=str(c.get("feature", name)),
            file=str(_require(c, "file", where)),
            criteria={k: float(v) for k, v in scores.items()},
            description=c.get("description", ""),
        ))
    return cases


def _read_yaml(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_project(root: Optional[os.PathLike] = None) -> ProjectConfig:
    root = Path(root or os.getcwd()).resolve()
    cfg_path = root / CONFIG_FILE
    if not cfg_path.exists():
        raise ConfigError(f"{CONFIG_FILE} not found in {root} (run 'kairotest init')")
    raw = _norm(_read_yaml(cfg_path) or {}, "root")
    # Each environment resolves its own variables: a secret missing for staging
    # must not prevent from using another environment.
    raw_envs = raw.pop("environments", None)
    raw = _interpolate(raw)

    project = _norm(raw.get("project"), "project")
    criteria = _parse_criteria(raw.get("criteria"))

    rules = _norm(raw.get("rules"), "rules")
    fb = _norm(raw.get("feedback"), "feedback")
    fb_criterion = fb.get("criterion", next(iter(criteria)))
    if fb_criterion not in criteria:
        raise ConfigError(f"feedback.criterion '{fb_criterion}' is not a declared criterion")
    feedback = FeedbackRules(
        criterion=fb_criterion,
        increment=float(fb.get("increment", 0.5)),
        max=float(fb.get("max", 5.0)),
        decrement=float(fb.get("decrement", 0.25)),
        stability_runs=int(fb.get("stability_runs", 3)),
        min=float(fb.get("min", 1.0)),
    )
    if feedback.stability_runs < 1:
        raise ConfigError("feedback.stability_runs must be >= 1")

    envs = {n: _parse_environment(n, e)
            for n, e in _norm(raw_envs, "environments").items()}
    tiebreaker = [_TIEBREAK_ALIASES.get(t, t) for t in (rules.get("tiebreaker") or [])]

    db_path = os.environ.get(DB_ENV_VAR) or raw.get("database", ".kairotest/history.db")
    runner = _norm(raw.get("runner"), "runner")

    cases_path = root / CASES_FILE
    cases_raw = _interpolate(_read_yaml(cases_path)) if cases_path.exists() else []

    return ProjectConfig(
        root=root,
        name=str(project.get("name", root.name)),
        version=str(project.get("version", "")),
        criteria=criteria,
        absolute_priority=list(rules.get("absolute_priority") or []),
        critical_threshold=float(rules.get("critical_threshold", 4.0)),
        tiebreaker=tiebreaker,
        feedback=feedback,
        environments=envs,
        database=(root / db_path).resolve(),
        reports_dir=(root / raw.get("reports", "reports")).resolve(),
        runner_args=[str(a) for a in (runner.get("args") or [])],
        test_cases=_parse_cases(cases_raw, criteria),
    )
