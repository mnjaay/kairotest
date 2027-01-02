"""Tell a test failure from a breakdown of the test infrastructure.

When Appium or the browser driver goes down, Robot reports every test as FAIL,
although nothing was learned about the application. The patterns are kept
narrow on purpose: an unreachable *application* stays a real failure.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from ..config import Environment

_COMMON = [
    # Browser library (Playwright)
    r"Playwright process exited with code",
    r"Playwright process has been terminated",
    r"Could not connect to the playwright process",
    r"RF-Browser dependencies not found",
    r"Couldn't execute node\.",
    r"Executable doesn't exist at",
]
_MOBILE = [
    r"ProtocolError: \('Connection aborted",              # Appium died during a command
    r"Could not proxy command to the remote server",
    r"cannot be proxied to UiAutomator2 server",
    r"A session is either terminated or not started",
    r"No application is open",                            # the session was never opened, or lost
    r"Could not find a connected Android device",
]


def is_infrastructure_error(message: str, env: Environment) -> bool:
    # A real failure followed by a teardown that breaks is still a real failure
    message = message.split("Also teardown failed:", 1)[0]
    patterns = list(_COMMON)
    if env.type == "mobile":
        patterns += _MOBILE
        url = urlsplit(env.appium_url)
        if url.hostname:
            port = url.port or (443 if url.scheme == "https" else 80)
            # urllib3 error naming the Appium server, not the backend of the application
            patterns.append(r"HTTPS?Connection(Pool)?\(host='%s', port=%d\)"
                            % (re.escape(url.hostname), port))
    return any(re.search(p, message, re.IGNORECASE) for p in patterns)
