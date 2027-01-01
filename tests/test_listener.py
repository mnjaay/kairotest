import io
import sys

from kairotest.runners.listener import ConsoleListener


def _capture(monkeypatch, encoding):
    buffer = io.BytesIO()
    stream = io.TextIOWrapper(buffer, encoding=encoding)
    monkeypatch.setattr(sys, "__stdout__", stream)
    return buffer, stream


def test_icons_per_status(monkeypatch):
    buffer, stream = _capture(monkeypatch, "utf-8")
    listener = ConsoleListener()
    for status in ("PASS", "SKIP", "FAIL"):
        listener.end_test("T", {"status": status})
    stream.flush()
    lines = buffer.getvalue().decode("utf-8").splitlines()
    assert [line.split()[0] for line in lines] == ["✓", "-", "✗"]


def test_console_without_utf8_does_not_crash(monkeypatch):
    buffer, stream = _capture(monkeypatch, "cp1252")
    listener = ConsoleListener()
    listener.start_test("T", {})
    listener.end_test("T", {"status": "PASS"})
    stream.flush()
    out = buffer.getvalue().decode("cp1252")
    assert "T" in out and "PASS" in out
