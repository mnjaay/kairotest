"""Robot listener: prints each test as it starts and ends.

Robot captures sys.stdout during execution (for its log), so we write
directly to the process's original standard output.
"""

import sys


def _out(text: str):
    stream = sys.__stdout__
    try:
        stream.write(text + "\n")
    except UnicodeEncodeError:
        # Console without UTF-8 (e.g. cp1252 on Windows): replace unsupported symbols
        encoding = stream.encoding or "ascii"
        stream.write((text + "\n").encode(encoding, "replace").decode(encoding))
    stream.flush()


class ConsoleListener:
    ROBOT_LISTENER_API_VERSION = 2

    def start_test(self, name, attrs):
        _out(f"   ▶  {name} — running...")

    def end_test(self, name, attrs):
        icon = {"PASS": "✓", "SKIP": "-"}.get(attrs.get("status"), "✗")
        _out(f"   {icon}  {name} — {attrs.get('status')}")
