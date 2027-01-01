import yaml

from kairotest.campaign import evaluate_gate, run_campaign
from kairotest.cli import main
from kairotest.config import load_project
from kairotest.targets import capability_to_var, robot_variables


def test_capability_to_var():
    assert capability_to_var("platformName") == "PLATFORM_NAME"
    assert capability_to_var("appium:appPackage") == "APP_PACKAGE"
    assert capability_to_var("appium:udid") == "UDID"


def test_web_variables(project_dir):
    p = load_project(project_dir)
    v = robot_variables(p, p.environment("site"))
    assert v["BROWSER"] == "firefox" and v["HEADLESS"] is False
    assert v["BASE_URL"].startswith("file:///") and v["BASE_URL"].endswith("demo/index.html")
    assert v["KAIROTEST_ENV_TYPE"] == "web"


def test_mobile_variables(project_dir):
    p = load_project(project_dir)
    v = robot_variables(p, p.environment("phone"))
    # empty capability: left out of the dictionary but defined (empty) as a variable
    assert v["CAPABILITIES"] == {"platformName": "Android", "appium:appPackage": "com.x"}
    assert v["APP_PACKAGE"] == "com.x" and v["UDID"] == "" and v["APP_PATH"] == ""
    assert v["REMOTE_URL"] == "http://127.0.0.1:4723"


def test_full_campaign_with_real_robot(project_dir):
    """End-to-end campaign: real Robot Framework, database, feedback, report."""
    result = run_campaign(load_project(project_dir), "local")

    assert {o.case.name: o.status for o in result.outcomes} == {
        "Login": "PASS", "Payment": "PASS", "Search": "FAIL"}
    assert [o.case.name for o in result.outcomes] == ["Login", "Payment", "Search"]
    search = result.outcomes[2]
    assert "deliberate failure" in search.error
    assert search.adjustment["type"] == "up"
    # Search: score 3.4 < threshold 4 -> failure reported but not blocking
    assert result.gate.blocking is False
    assert result.gate.non_critical == [("Search", 3.4)]
    assert result.report_path.exists()
    assert result.pdf_path is not None and result.pdf_path.exists()
    assert result.pdf_path.read_bytes().startswith(b"%PDF")
    assert (result.output_dir / "log.html").exists()
    variables = yaml.safe_load((result.output_dir / "variables.yaml").read_text(encoding="utf-8"))
    assert variables["EXPECTED"] == "ok"


def test_feature_filter_runs_only_that_feature(project_dir):
    result = run_campaign(load_project(project_dir), "local", feature="payment")
    assert [o.case.name for o in result.outcomes] == ["Payment"]


def test_gate_blocks_on_critical_failure(project_dir):
    robot = project_dir / "tests" / "suite.robot"
    robot.write_text(robot.read_text(encoding="utf-8").replace(
        "Payment\n    Should Be Equal    ${EXPECTED}    ok", "Payment\n    Fail    critical"),
        encoding="utf-8")
    result = run_campaign(load_project(project_dir), "local")
    assert result.gate.blocking is True
    assert result.gate.critical == [("Payment", 4.3)]
    assert main(["-p", str(project_dir), "run", "-e", "local"]) == 1
    assert main(["-p", str(project_dir), "run", "-e", "local", "--no-gate"]) == 0


def test_missing_test_is_reported_as_failure(project_dir):
    cases = project_dir / "test_cases.yaml"
    cases.write_text(cases.read_text(encoding="utf-8").replace("name: Payment", "name: Payment_Renamed"),
                     encoding="utf-8")
    result = run_campaign(load_project(project_dir), "local")
    renamed = next(o for o in result.outcomes if o.case.name == "Payment_Renamed")
    assert renamed.status == "FAIL" and "not found" in renamed.error


def test_gate_evaluation_uses_campaign_score():
    class O:
        def __init__(self, name, status, score):
            self.case = type("C", (), {"name": name})()
            self.status, self.score_campaign = status, score
    gate = evaluate_gate([O("a", "FAIL", 4.0), O("b", "FAIL", 3.9), O("c", "PASS", 5)], 4.0)
    assert gate.blocking and gate.critical == [("a", 4.0)] and gate.non_critical == [("b", 3.9)]


def test_cli_init_list_history(tmp_path, capsys):
    for kind in ("web", "mobile"):
        target = tmp_path / kind
        assert main(["init", kind, str(target)]) == 0
        assert (target / "kairotest.yaml").exists()
        assert (target / "tests" / "login.robot").exists()
        assert main(["-p", str(target), "list"]) == 0
    out = capsys.readouterr().out
    assert out.index("Login_Valid") < out.index("Product_Search")
    assert main(["-p", str(tmp_path / "web"), "history"]) == 0
    assert main(["-p", str(tmp_path / "web"), "run", "-e", "unknown"]) == 2
    assert main(["-p", str(tmp_path / "web"), "list", "--module", "search"]) == 0
