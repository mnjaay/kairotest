"""Per-project SQLite history: test cases, criterion scores, executions,
anomalies, campaigns and score adjustments.

Criteria are stored as rows (test, criterion, value) rather than columns, so a
project can declare as many criteria as it wants.
The priority score is never stored as a source of truth: it is recomputed from
the criterion values and the current weights, so changing weights can never
leave stale scores behind.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

SCHEMA = """
CREATE TABLE IF NOT EXISTS test_case (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT '',
    feature     TEXT NOT NULL,
    file        TEXT NOT NULL,
    active      INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at  TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS criterion_value (
    test_id       INTEGER NOT NULL REFERENCES test_case(id),
    criterion     TEXT NOT NULL,
    value         REAL NOT NULL,
    initial_value REAL NOT NULL,   -- expert score: floor of the feedback loop
    PRIMARY KEY (test_id, criterion)
);
CREATE TABLE IF NOT EXISTS campaign (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    environment   TEXT NOT NULL,
    started_at    TEXT DEFAULT CURRENT_TIMESTAMP,
    duration_s    INTEGER,
    nb_tests      INTEGER,
    nb_pass       INTEGER,
    nb_fail       INTEGER,
    gate_blocking INTEGER,
    report_path   TEXT
);
CREATE TABLE IF NOT EXISTS execution (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER REFERENCES campaign(id),
    test_id     INTEGER NOT NULL REFERENCES test_case(id),
    environment TEXT NOT NULL,
    executed_at TEXT DEFAULT CURRENT_TIMESTAMP,
    result      TEXT NOT NULL,
    duration_ms INTEGER DEFAULT 0,
    error       TEXT DEFAULT '',
    logs        TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS anomaly (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    execution_id INTEGER NOT NULL REFERENCES execution(id),
    description  TEXT,
    severity     TEXT,
    status       TEXT DEFAULT 'open',
    detected_at  TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS score_history (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    test_id    INTEGER NOT NULL REFERENCES test_case(id),
    criterion  TEXT,
    old_value  REAL,
    new_value  REAL,
    old_score  REAL,
    new_score  REAL,
    reason     TEXT,
    changed_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_execution_test ON execution(test_id, id);
"""


@dataclass
class TestCase:
    id: int
    name: str
    feature: str
    file: str
    description: str = ""
    criteria: Dict[str, float] = field(default_factory=dict)
    initial: Dict[str, float] = field(default_factory=dict)
    anomalies: int = 0
    updated_at: str = ""
    score: float = 0.0


class Database:

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    # ---------- test cases ----------

    def sync_cases(self, cases, score_fn) -> Dict[str, List[str]]:
        """Align the database with test_cases.yaml.

        - new case: created with its scores (value = initial expert score);
        - expert score changed in the YAML: value AND floor are reset;
        - unchanged expert score: the value adjusted by the feedback loop is kept;
        - case removed from the YAML: deactivated (its history is kept).
        score_fn(dict criterion->value) computes the score for the history log.
        """
        report = {"added": [], "updated": [], "deactivated": [], "reactivated": []}
        names = {c.name for c in cases}
        with self._conn() as conn:
            for case in cases:
                row = conn.execute(
                    "SELECT id, active FROM test_case WHERE name = ?", (case.name,)).fetchone()
                if row is None:
                    tid = conn.execute(
                        "INSERT INTO test_case (name, description, feature, file) VALUES (?, ?, ?, ?)",
                        (case.name, case.description, case.feature, case.file)).lastrowid
                    conn.executemany(
                        "INSERT INTO criterion_value (test_id, criterion, value, initial_value) "
                        "VALUES (?, ?, ?, ?)",
                        [(tid, k, v, v) for k, v in case.criteria.items()])
                    report["added"].append(case.name)
                    continue

                tid, active = row
                if not active:
                    report["reactivated"].append(case.name)
                conn.execute(
                    "UPDATE test_case SET active = 1, feature = ?, file = ?, description = ?, "
                    "updated_at = CASE WHEN feature != ? OR file != ? OR description != ? "
                    "THEN CURRENT_TIMESTAMP ELSE updated_at END WHERE id = ?",
                    (case.feature, case.file, case.description,
                     case.feature, case.file, case.description, tid))
                current = {
                    r[0]: (r[1], r[2]) for r in conn.execute(
                        "SELECT criterion, value, initial_value FROM criterion_value WHERE test_id = ?",
                        (tid,))
                }
                before = {k: v[0] for k, v in current.items()}
                after = {}
                for crit, score in case.criteria.items():
                    if crit not in current:
                        conn.execute(
                            "INSERT INTO criterion_value (test_id, criterion, value, initial_value) "
                            "VALUES (?, ?, ?, ?)", (tid, crit, score, score))
                        after[crit] = score
                    elif current[crit][1] != score:
                        conn.execute(
                            "UPDATE criterion_value SET value = ?, initial_value = ? "
                            "WHERE test_id = ? AND criterion = ?", (score, score, tid, crit))
                        after[crit] = score
                    else:
                        after[crit] = current[crit][0]   # value adjusted by the feedback loop
                for crit in set(current) - set(case.criteria):   # criteria removed from config
                    conn.execute("DELETE FROM criterion_value WHERE test_id = ? AND criterion = ?",
                                 (tid, crit))
                if after != before:
                    conn.execute(
                        "UPDATE test_case SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (tid,))
                    conn.execute(
                        "INSERT INTO score_history (test_id, old_score, new_score, reason) "
                        "VALUES (?, ?, ?, ?)",
                        (tid, score_fn(before), score_fn(after), "Scores changed in test_cases.yaml"))
                    report["updated"].append(case.name)

            placeholders = ",".join("?" * len(names)) or "''"
            for (name,) in conn.execute(
                f"SELECT name FROM test_case WHERE active = 1 AND name NOT IN ({placeholders})",
                tuple(names),
            ).fetchall():
                conn.execute("UPDATE test_case SET active = 0 WHERE name = ?", (name,))
                report["deactivated"].append(name)
        return report

    def active_cases(self, feature: Optional[str] = None) -> List[TestCase]:
        sql = ("SELECT id, name, feature, file, description, updated_at "
               "FROM test_case WHERE active = 1")
        params: tuple = ()
        if feature:
            sql += " AND feature = ?"
            params = (feature,)
        sql += " ORDER BY id"
        with self._conn() as conn:
            cases = [TestCase(id=r[0], name=r[1], feature=r[2], file=r[3],
                              description=r[4] or "", updated_at=r[5] or "")
                     for r in conn.execute(sql, params)]
            for case in cases:
                for crit, val, init in conn.execute(
                    "SELECT criterion, value, initial_value FROM criterion_value WHERE test_id = ?",
                    (case.id,),
                ):
                    case.criteria[crit] = val
                    case.initial[crit] = init
                case.anomalies = conn.execute(
                    "SELECT COUNT(*) FROM anomaly a JOIN execution e ON a.execution_id = e.id "
                    "WHERE e.test_id = ?", (case.id,)).fetchone()[0]
        return cases

    def features(self) -> List[str]:
        with self._conn() as conn:
            return [r[0] for r in conn.execute(
                "SELECT DISTINCT feature FROM test_case WHERE active = 1 ORDER BY feature")]

    def criterion(self, test_id: int, criterion: str) -> Tuple[Optional[float], Optional[float]]:
        """(current value, initial value) of one criterion of a test."""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT value, initial_value FROM criterion_value WHERE test_id = ? AND criterion = ?",
                (test_id, criterion)).fetchone()
        return (row[0], row[1]) if row else (None, None)

    def criteria_of(self, test_id: int) -> Dict[str, float]:
        with self._conn() as conn:
            return {r[0]: r[1] for r in conn.execute(
                "SELECT criterion, value FROM criterion_value WHERE test_id = ?", (test_id,))}

    def set_criterion(self, test_id: int, criterion: str, value: float,
                      old_score: float, new_score: float, reason: str):
        old, _ = self.criterion(test_id, criterion)
        with self._conn() as conn:
            conn.execute(
                "UPDATE criterion_value SET value = ? WHERE test_id = ? AND criterion = ?",
                (value, test_id, criterion))
            conn.execute(
                "INSERT INTO score_history (test_id, criterion, old_value, new_value, "
                "old_score, new_score, reason) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (test_id, criterion, old, value, old_score, new_score, reason))

    def consecutive_passes(self, test_id: int) -> int:
        """Most recent consecutive PASS results (excluding the current run).
        Skipped tests (SKIP) neither break nor extend the streak."""
        count = 0
        with self._conn() as conn:
            for (result,) in conn.execute(
                "SELECT result FROM execution WHERE test_id = ? AND result != 'SKIP' "
                "ORDER BY id DESC", (test_id,)
            ):
                if result != "PASS":
                    break
                count += 1
        return count

    # ---------- campaigns ----------

    def start_campaign(self, environment: str) -> int:
        with self._conn() as conn:
            return conn.execute(
                "INSERT INTO campaign (environment) VALUES (?)", (environment,)).lastrowid

    def finish_campaign(self, campaign_id: int, duration_s: int, nb_tests: int,
                        nb_pass: int, nb_fail: int, gate_blocking: bool, report_path: str):
        with self._conn() as conn:
            conn.execute(
                "UPDATE campaign SET duration_s = ?, nb_tests = ?, nb_pass = ?, nb_fail = ?, "
                "gate_blocking = ?, report_path = ? WHERE id = ?",
                (duration_s, nb_tests, nb_pass, nb_fail, int(gate_blocking),
                 report_path, campaign_id))

    def save_execution(self, campaign_id: Optional[int], test_id: int, environment: str,
                       result: str, duration_ms: int, error: str, logs: str,
                       severity: Optional[str] = None) -> int:
        with self._conn() as conn:
            exec_id = conn.execute(
                "INSERT INTO execution (campaign_id, test_id, environment, result, "
                "duration_ms, error, logs) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (campaign_id, test_id, environment, result, duration_ms, error, logs)).lastrowid
            if result == "FAIL":
                conn.execute(
                    "INSERT INTO anomaly (execution_id, description, severity) VALUES (?, ?, ?)",
                    (exec_id, error or "Scenario failed", severity or "major"))
        return exec_id

    def campaigns(self, limit: int = 20) -> list:
        with self._conn() as conn:
            return conn.execute(
                "SELECT id, environment, started_at, duration_s, nb_tests, nb_pass, nb_fail, "
                "gate_blocking, report_path FROM campaign ORDER BY id DESC LIMIT ?",
                (limit,)).fetchall()
