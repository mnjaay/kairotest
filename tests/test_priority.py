from kairotest.campaign import open_project_db, sync
from kairotest.config import load_project


def setup(project_dir):
    project = load_project(project_dir)
    db, engine = open_project_db(project)
    sync(project, db, engine)
    return project, db, engine


def case(db, name):
    return next(c for c in db.active_cases() if c.name == name)


def record(db, c, result):
    db.save_execution(None, c.id, "local", result, 10, "", "")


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
    adj = engine.adjust(c, failed=True)
    assert adj["type"] == "up"
    assert (adj["value_before"], adj["value_after"]) == (3, 3.5)
    assert adj["score_after"] == round(adj["score_before"] + 0.3 * 0.5, 4)
    assert db.criterion(c.id, "criticality") == (3.5, 3)


def test_failure_capped_at_max(project_dir):
    _, db, engine = setup(project_dir)
    c = case(db, "Payment")          # criticality 4
    engine.adjust(c, failed=True)
    engine.adjust(c, failed=True)
    adj = engine.adjust(c, failed=True)
    assert adj["type"] == "none" and "maximum" in adj["reason"]
    assert db.criterion(c.id, "criticality")[0] == 5


def test_decrease_after_stability_never_below_initial(project_dir):
    _, db, engine = setup(project_dir)
    c = case(db, "Search")
    engine.adjust(c, failed=True)              # 3 -> 3.5
    record(db, c, "FAIL")
    types = []
    for _ in range(6):
        types.append(engine.adjust(c, failed=False)["type"])
        record(db, c, "PASS")
    # decrease on the 3rd and 6th consecutive pass: 3.5 -> 3.25 -> 3.0 (floor = expert score)
    assert types == ["none", "none", "down", "none", "none", "down"]
    assert db.criterion(c.id, "criticality")[0] == 3.0
    for _ in range(3):
        adj = engine.adjust(c, failed=False)
        record(db, c, "PASS")
    assert adj["type"] == "none"
    assert db.criterion(c.id, "criticality")[0] == 3.0


def test_skip_does_not_break_pass_streak(project_dir):
    _, db, _ = setup(project_dir)
    c = case(db, "Search")
    for r in ["PASS", "SKIP", "PASS"]:
        record(db, c, r)
    assert db.consecutive_passes(c.id) == 2


def test_sync_keeps_feedback_unless_expert_score_changes(project_dir):
    project, db, engine = setup(project_dir)
    c = case(db, "Search")
    engine.adjust(c, failed=True)              # criticality 3 -> 3.5
    sync(project, db, engine)                  # YAML unchanged: adjusted value kept
    assert db.criterion(c.id, "criticality") == (3.5, 3)

    yaml_path = project_dir / "test_cases.yaml"
    yaml_path.write_text(yaml_path.read_text(encoding="utf-8").replace(
        "risk: 3, criticality: 3", "risk: 3, criticality: 2"), encoding="utf-8")
    report = sync(load_project(project_dir), db, engine)
    assert report["updated"] == ["Search"]
    assert db.criterion(c.id, "criticality") == (2, 2)


def test_sync_deactivates_removed_cases(project_dir):
    _, db, engine = setup(project_dir)
    yaml_path = project_dir / "test_cases.yaml"
    text = yaml_path.read_text(encoding="utf-8")
    yaml_path.write_text(text[:text.index("- {name: Search")], encoding="utf-8")
    report = sync(load_project(project_dir), db, engine)
    assert report["deactivated"] == ["Search"]
    assert [c.name for c in db.active_cases()] == ["Login", "Payment"]
