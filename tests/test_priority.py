import sqlite3

from kairotest.campaign import open_project_db, sync
from kairotest.config import load_project
from kairotest.db import Database


def setup(project_dir):
    project = load_project(project_dir)
    db, engine = open_project_db(project)
    sync(project, db, engine)
    return project, db, engine


def case(db, name, env="local"):
    return next(c for c in db.active_cases(environment=env) if c.name == name)


def record(db, c, result, env="local"):
    db.save_execution(None, c.id, env, result, 10, "", "")


def test_score_is_weighted_sum(project_dir):
    _, db, engine = setup(project_dir)
    # Payment: 0.5*5 + 0.3*4 + 0.2*3
    assert engine.score(case(db, "Payment").criteria) == 4.3


def test_absolute_priority_first_then_score(project_dir):
    _, db, engine = setup(project_dir)
    assert [c.name for c in engine.prioritize(db.active_cases())] == ["Login", "Payment", "Search"]


def test_failure_raises_feedback_criterion(project_dir):
    _, db, engine = setup(project_dir)
    c = case(db, "Search")
    adj = engine.adjust(c, failed=True, environment="local")
    assert adj["type"] == "up"
    assert (adj["value_before"], adj["value_after"]) == (3, 3.5)
    assert adj["score_after"] == round(adj["score_before"] + 0.3 * 0.5, 4)
    assert db.criterion(c.id, "criticality", "local") == (3.5, 3)


def test_failure_capped_at_max(project_dir):
    _, db, engine = setup(project_dir)
    c = case(db, "Payment")          # criticality 4
    engine.adjust(c, failed=True, environment="local")
    engine.adjust(c, failed=True, environment="local")
    adj = engine.adjust(c, failed=True, environment="local")
    assert adj["type"] == "none" and "maximum" in adj["reason"]
    assert db.criterion(c.id, "criticality", "local")[0] == 5


def test_decrease_after_stability_never_below_initial(project_dir):
    _, db, engine = setup(project_dir)
    c = case(db, "Search")
    engine.adjust(c, failed=True, environment="local")              # 3 -> 3.5
    record(db, c, "FAIL")
    types = []
    for _ in range(6):
        types.append(engine.adjust(c, failed=False, environment="local")["type"])
        record(db, c, "PASS")
    # decrease on the 3rd and 6th consecutive pass: 3.5 -> 3.25 -> 3.0 (floor = expert score)
    assert types == ["none", "none", "down", "none", "none", "down"]
    assert db.criterion(c.id, "criticality", "local")[0] == 3.0
    for _ in range(3):
        adj = engine.adjust(c, failed=False, environment="local")
        record(db, c, "PASS")
    assert adj["type"] == "none"
    assert db.criterion(c.id, "criticality", "local")[0] == 3.0


def test_no_verdict_does_not_break_pass_streak(project_dir):
    _, db, _ = setup(project_dir)
    c = case(db, "Search")
    for r in ["PASS", "SKIP", "ERROR", "PASS"]:
        record(db, c, r)
    assert db.consecutive_passes(c.id, "local") == 2


def test_sync_keeps_feedback_unless_expert_score_changes(project_dir):
    project, db, engine = setup(project_dir)
    c = case(db, "Search")
    engine.adjust(c, failed=True, environment="local")              # criticality 3 -> 3.5
    sync(project, db, engine)                  # YAML unchanged: adjusted value kept
    assert db.criterion(c.id, "criticality", "local") == (3.5, 3)

    yaml_path = project_dir / "test_cases.yaml"
    yaml_path.write_text(yaml_path.read_text(encoding="utf-8").replace(
        "risk: 3, criticality: 3", "risk: 3, criticality: 2"), encoding="utf-8")
    report = sync(load_project(project_dir), db, engine)
    assert report["updated"] == ["Search"]
    assert db.criterion(c.id, "criticality", "local") == (2, 2)


def test_sync_deactivates_removed_cases(project_dir):
    _, db, engine = setup(project_dir)
    yaml_path = project_dir / "test_cases.yaml"
    text = yaml_path.read_text(encoding="utf-8")
    yaml_path.write_text(text[:text.index("- {name: Search")], encoding="utf-8")
    report = sync(load_project(project_dir), db, engine)
    assert report["deactivated"] == ["Search"]
    assert [c.name for c in db.active_cases()] == ["Login", "Payment"]


def test_environments_learn_separately(project_dir):
    project, db, engine = setup(project_dir)
    for _ in range(3):
        c = case(db, "Search", "dev")
        engine.adjust(c, failed=True, environment="dev")
        record(db, c, "FAIL", "dev")
    dev, staging = case(db, "Search", "dev"), case(db, "Search", "staging")
    assert (dev.criteria["criticality"], dev.anomalies) == (4.5, 3)
    assert (staging.criteria["criticality"], staging.anomalies) == (3, 0)
    # passes in staging do not build a streak in dev
    record(db, c, "PASS", "staging")
    assert db.consecutive_passes(c.id, "dev") == 0
    # a new expert score resets what was learned everywhere
    yaml_path = project_dir / "test_cases.yaml"
    yaml_path.write_text(yaml_path.read_text(encoding="utf-8").replace(
        "risk: 3, criticality: 3", "risk: 3, criticality: 2"), encoding="utf-8")
    sync(load_project(project_dir), db, engine)
    assert db.criterion(c.id, "criticality", "dev") == (2, 2)


def test_migration_of_a_0_2_0_database(tmp_path):
    path = tmp_path / "h.db"
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE test_case (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
            description TEXT DEFAULT '', feature TEXT NOT NULL, file TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1, created_at TEXT, updated_at TEXT);
        CREATE TABLE criterion_value (test_id INTEGER NOT NULL, criterion TEXT NOT NULL,
            value REAL NOT NULL, initial_value REAL NOT NULL, PRIMARY KEY (test_id, criterion));
        CREATE TABLE execution (id INTEGER PRIMARY KEY AUTOINCREMENT, campaign_id INTEGER,
            test_id INTEGER NOT NULL, environment TEXT NOT NULL, executed_at TEXT,
            result TEXT NOT NULL, duration_ms INTEGER, error TEXT, logs TEXT);
        CREATE TABLE score_history (id INTEGER PRIMARY KEY AUTOINCREMENT, test_id INTEGER NOT NULL,
            criterion TEXT, old_value REAL, new_value REAL, old_score REAL, new_score REAL,
            reason TEXT, changed_at TEXT);
        INSERT INTO test_case (name, feature, file) VALUES ('A', 'a', 'a.robot');
        INSERT INTO criterion_value VALUES (1, 'criticality', 4.0, 3.0), (1, 'risk', 2, 2);
        INSERT INTO execution (test_id, environment, result) VALUES
            (1, 'dev', 'FAIL'), (1, 'dev', 'FAIL'), (1, 'staging', 'PASS');
    """)
    conn.close()
    for _ in range(2):   # opening it again must not migrate twice
        db = Database(path)
        assert db.criteria_of(1, "dev") == {"criticality": 4.0, "risk": 2}
        assert db.criteria_of(1, "staging") == {"criticality": 3.0, "risk": 2}
    db.set_criterion(1, "criticality", 4.5, 1, 2, "x", "dev")
    assert db.criterion(1, "criticality", "dev") == (4.5, 3.0)
