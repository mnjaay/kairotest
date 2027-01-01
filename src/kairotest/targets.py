"""Turn an environment (web, mobile, generic) into Robot variables.

Variables are written to a YAML variable file passed to Robot
(--variablefile), so types are preserved (booleans, dictionaries).

Variables given to every test:
  KAIROTEST_ENV, KAIROTEST_ENV_TYPE, KAIROTEST_PROJECT
web    : BASE_URL, BROWSER, HEADLESS
mobile : REMOTE_URL, CAPABILITIES (full dictionary, to pass as-is to
         "Open Application ${REMOTE_URL} &{CAPABILITIES}"), plus each
         capability in UPPER_SNAKE_CASE (platformName -> PLATFORM_NAME,
         appium:udid -> UDID)
Entries of the environment's "variables" are added last and can therefore
override anything.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict

import yaml

from .config import Environment, ProjectConfig


def capability_to_var(name: str) -> str:
    name = name.split(":", 1)[-1]                      # appium:udid -> udid
    name = re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", name)
    return re.sub(r"[^A-Za-z0-9_]", "_", name).upper()


def robot_variables(project: ProjectConfig, env: Environment) -> Dict[str, Any]:
    variables: Dict[str, Any] = {
        "KAIROTEST_ENV": env.name,
        "KAIROTEST_ENV_TYPE": env.type,
        "KAIROTEST_PROJECT": project.name,
    }
    if env.type == "web":
        base_url = env.base_url
        if base_url.startswith("file:") and not base_url.startswith("file://"):
            # file:relative/path -> absolute URL from the project root
            base_url = (project.root / base_url[len("file:"):]).resolve().as_uri()
        variables.update({
            "BASE_URL": base_url,
            "BROWSER": env.browser,
            "HEADLESS": env.headless,
        })
    elif env.type == "mobile":
        caps = {k: v for k, v in env.capabilities.items() if v not in (None, "")}
        variables["REMOTE_URL"] = env.appium_url
        variables["CAPABILITIES"] = caps
        for key, value in env.capabilities.items():
            variables[capability_to_var(key)] = "" if value is None else value
    variables.update(env.variables)
    return variables


def write_variable_file(variables: Dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(variables, f, allow_unicode=True, sort_keys=False)
    return path
