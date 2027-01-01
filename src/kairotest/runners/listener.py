"""Robot listener: prints each test as it starts and ends.

Robot captures sys.stdout during execution (for its log), so we write
directly to the process's original standard output.
"""

import sys


def _out(text: str):
    stream = sys.__stdout__
    stream.write(text + "\n")
    stream.flush()


class ConsoleListener:
    ROBOT_LISTENER_API_VERSION = 2

    def start_test(self, name, attrs):
        _out(f"   ▶  {name} — running...")

    def end_test(self, name, attrs):
        icon = "✓" if attrs.get("status") == "PASS" else "✗"
        _out(f"   {icon}  {name} — {attrs.get('status')}")
