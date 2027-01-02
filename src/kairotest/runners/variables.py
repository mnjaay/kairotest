"""Robot variable file (dynamic) that reads the variables from memory.

Kairotest passes them in an environment variable of the Robot process, so that
resolved secrets are never written to disk. YAML keeps the types.
"""

import os

import yaml

ENV_VAR = "KAIROTEST_VARIABLES"


def _dot_dict(value):
    """Same conversion as Robot's own YAML variable files (${CAPS.key} works)."""
    from robot.utils import DotDict
    if isinstance(value, dict):
        return DotDict((k, _dot_dict(v)) for k, v in value.items())
    if isinstance(value, list):
        return [_dot_dict(v) for v in value]
    return value


def get_variables():
    # pop: processes started by the tests must not inherit the secrets
    variables = yaml.safe_load(os.environ.pop(ENV_VAR, "")) or {}
    return {k: _dot_dict(v) for k, v in variables.items()}
