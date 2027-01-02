import pytest

from kairotest.campaign import evaluate_gate, run_campaign
from kairotest.cli import main
from kairotest.config import Environment, load_project
from kairotest.runners import is_infrastructure_error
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


def test_missing_test_is_an_error_not_a_failure(project_dir):
    cases = project_dir / "test_cases.yaml"
    cases.write_text(cases.read_text(encoding="utf-8").replace("name: Payment", "name: Payment_Renamed"),
                     encoding="utf-8")
    result = run_campaign(load_project(project_dir), "local")
    renamed = next(o for o in result.outcomes if o.case.name == "Payment_Renamed")
    assert renamed.status == "ERROR" and "not found" in renamed.error
    assert renamed.adjustment["type"] == "none"
    assert result.gate.blocking and result.gate.unverified == [("Payment_Renamed", 4.3, "ERROR")]


def test_gate_evaluation_uses_campaign_score():
    class O:
        def __init__(self, name, status, score):
            self.case = type("C", (), {"name": name})()
            self.status, self.score_campaign = status, score
    gate = evaluate_gate([O("a", "FAIL", 4.0), O("b", "FAIL", 3.9), O("c", "PASS", 5)], 4.0)
    assert gate.blocking and gate.critical == [("a", 4.0)] and gate.non_critical == [("b", 3.9)]


def set_robot(project_dir, text):
    (project_dir / "tests" / "suite.robot").write_text(text, encoding="utf-8")


def test_secrets_are_not_written_to_disk(project_dir, monkeypatch):
    monkeypatch.setenv("MY_SECRET", "s3cr3t-value")
    cfg = project_dir / "kairotest.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace(
        "{EXPECTED: ok}", '{EXPECTED: ok, PASSWORD: "${env:MY_SECRET}", CAPS: {nested: {n: 1}}}'),
        encoding="utf-8")
    set_robot(project_dir, """
*** Test Cases ***
Login
    Should Be Equal As Integers    ${{len($PASSWORD)}}    12
    Should Be Equal    ${CAPS.nested.n}    ${1}
    Should Be Equal    ${{os.environ.get('KAIROTEST_VARIABLES')}}    ${None}
Payment
    No Operation
Search
    No Operation
""")
    old = project_dir / ".kairotest" / "runs" / "20270101_000000" / "variables.yaml"
    old.parent.mkdir(parents=True)
    old.write_text("PASSWORD: s3cr3t-value", encoding="utf-8")   # left by 0.2.0
    result = run_campaign(load_project(project_dir), "local")
    assert [o.status for o in result.outcomes] == ["PASS"] * 3, result.outcomes[0].error
    leaks = [p for p in project_dir.rglob("*") if p.is_file() and b"s3cr3t-value" in p.read_bytes()]
    assert leaks == []


@pytest.mark.parametrize("output", [None, "<robot><suite>"])
def test_robot_crash_teaches_nothing_and_blocks(project_dir, monkeypatch, output):
    import sys
    from kairotest.runners import RobotRunner

    def crash(self, suites, tests=()):
        code = "import sys; print('boom'); "
        if output:
            code += f"open({str(self.output_dir / 'output.xml')!r}, 'w').write({output!r}); "
        return [sys.executable, "-c", code + "sys.exit(255)"]

    monkeypatch.setattr(RobotRunner, "build_command", crash)
    result = run_campaign(load_project(project_dir), "local")
    assert {o.status for o in result.outcomes} == {"ERROR"}
    assert all("boom" in o.error and o.adjustment["type"] == "none" for o in result.outcomes)
    assert (result.nb_fail, result.nb_error) == (0, 3)
    assert result.gate.blocking
    assert result.pdf_path is not None
    # even when no critical test is selected
    result = run_campaign(load_project(project_dir), "local", feature="search")
    assert result.gate.blocking and result.gate.no_verdict


def test_tests_not_started_after_a_fatal_error(project_dir):
    set_robot(project_dir, """
*** Test Cases ***
Login
    Fatal Error    stop
Payment
    No Operation
Search
    No Operation
""")
    result = run_campaign(load_project(project_dir), "local")
    assert [o.status for o in result.outcomes] == ["FAIL", "ERROR", "ERROR"]


def test_skipped_critical_test_blocks(project_dir):
    set_robot(project_dir, """
*** Test Cases ***
Login
    No Operation
Payment
    Skip    not today
Search
    Skip    not today
""")
    result = run_campaign(load_project(project_dir), "local")
    assert result.gate.blocking
    assert result.gate.unverified == [("Payment", 4.3, "SKIP")]   # Search is not critical


def test_unreachable_appium_is_an_infrastructure_error(project_dir):
    set_robot(project_dir, """
*** Test Cases ***
Login
    Evaluate    urllib3.PoolManager().request('POST', $REMOTE_URL + '/session', retries=0)    modules=urllib3
Payment
    No Operation
Search
    Fail    wrong label
""")
    pytest.importorskip("urllib3")
    cfg = project_dir / "kairotest.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace(
        "type: mobile", 'type: mobile\n    appium_url: "http://127.0.0.1:9"'), encoding="utf-8")
    result = run_campaign(load_project(project_dir), "phone")
    assert [o.status for o in result.outcomes] == ["ERROR", "PASS", "FAIL"], result.outcomes[0].error


def test_infrastructure_error_detection():
    phone = Environment("phone", "mobile", appium_url="http://127.0.0.1:4723")
    web = Environment("site", "web")
    appium = ("MaxRetryError: HTTPConnectionPool(host='127.0.0.1', port=4723): "
              "Max retries exceeded with url: /session")
    assert is_infrastructure_error(appium, phone)
    assert is_infrastructure_error("Parent suite setup failed:\n" + appium, phone)
    assert is_infrastructure_error("Could not connect to the playwright process at 127.0.0.1:1.", web)
    # the application itself, or a real failure followed by a broken teardown
    assert not is_infrastructure_error(appium.replace("4723", "8080"), phone)
    assert not is_infrastructure_error("page.goto: net::ERR_CONNECTION_REFUSED", web)
    assert not is_infrastructure_error("'a' != 'b'\n\nAlso teardown failed:\n" + appium, phone)


def test_missing_variable_does_not_block_other_commands(project_dir, monkeypatch, capsys):
    monkeypatch.delenv("STAGING_URL", raising=False)
    cfg = project_dir / "kairotest.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace(
        '"file:demo/index.html"', '"${env:STAGING_URL}"'), encoding="utf-8")
    base = ["-p", str(project_dir)]
    assert main(base + ["run", "-e", "phone", "--dry-run"]) == 0
    assert main(base + ["list", "-e", "local"]) == 0
    assert "'site' cannot run, missing variable(s): STAGING_URL" in capsys.readouterr().out
    assert main(base + ["run", "-e", "site"]) == 2
    assert main(base + ["list", "-e", "nope"]) == 2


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
