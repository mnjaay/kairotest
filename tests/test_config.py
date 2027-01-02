import pytest

from kairotest.config import ConfigError, load_project

from conftest import CONFIG, write_project

FRENCH_CONFIG = """
projet: {nom: Demo FR}
criteres:
  risque:    {poids: 0.5, echelle: [1, 5]}
  criticite: {poids: 0.5}
regles:
  priorite_absolue: [connexion]
  seuil_critique: 3.5
  departage: [risque, historique_anomalies, date_modification]
feedback: {critere: criticite, seuil_stabilite: 2}
environnements:
  web: {type: web, base_url: "https://x", navigateur: webkit, apres_campagne: ["echo fin"]}
base_de_donnees: data/h.db
rapports: out
runner: {arguments: ["--loglevel", "DEBUG"]}
"""
FRENCH_CASES = """
- {nom: A, fonctionnalite: connexion, fichier: a.robot, criteres: {risque: 2, criticite: 3}}
"""


def test_load_project(project_dir):
    p = load_project(project_dir)
    assert p.name == "Demo"
    assert list(p.criteria) == ["risk", "criticality", "frequency"]
    assert p.feedback.criterion == "criticality"
    assert p.environment("site").browser == "firefox"
    assert p.environment("site").headless is False
    assert len(p.test_cases) == 3
    assert p.database == (project_dir / ".kairotest" / "history.db").resolve()


def test_french_keys_are_accepted(tmp_path):
    p = load_project(write_project(tmp_path, config=FRENCH_CONFIG, cases=FRENCH_CASES))
    assert p.name == "Demo FR"
    assert p.criteria["risque"].weight == 0.5
    assert p.absolute_priority == ["connexion"] and p.critical_threshold == 3.5
    assert p.tiebreaker == ["risque", "anomaly_history", "last_modified"]
    assert p.feedback.criterion == "criticite" and p.feedback.stability_runs == 2
    env = p.environment("web")
    assert env.browser == "webkit" and env.after == ["echo fin"]
    assert p.database == (tmp_path / "data" / "h.db").resolve()
    assert p.reports_dir == (tmp_path / "out").resolve()
    assert p.runner_args == ["--loglevel", "DEBUG"]
    case = p.test_cases[0]
    assert (case.name, case.feature, case.file) == ("A", "connexion", "a.robot")


def test_same_key_in_both_languages_is_rejected(tmp_path):
    cfg = CONFIG.replace("project:", "projet: {nom: X}\nproject:")
    with pytest.raises(ConfigError, match="defined twice"):
        load_project(write_project(tmp_path, config=cfg))


def test_weights_must_sum_to_one(tmp_path):
    bad = CONFIG.replace("weight: 0.2", "weight: 0.3")
    with pytest.raises(ConfigError, match="sum to 1.0"):
        load_project(write_project(tmp_path, config=bad))


def test_case_missing_criterion(tmp_path):
    cases = "- {name: A, file: a.robot, criteria: {risk: 1, criticality: 1}}"
    with pytest.raises(ConfigError, match="missing scores"):
        load_project(write_project(tmp_path, cases=cases))


def test_case_out_of_scale(tmp_path):
    cases = "- {name: A, file: a.robot, criteria: {risk: 9, criticality: 1, frequency: 1}}"
    with pytest.raises(ConfigError, match="outside the scale"):
        load_project(write_project(tmp_path, cases=cases))


def test_env_interpolation(tmp_path, monkeypatch):
    cfg = CONFIG.replace("EXPECTED: ok", 'EXPECTED: "${env:MY_VAR}", OTHER: "${env:ABSENT:-fallback}"')
    monkeypatch.setenv("MY_VAR", "secret")
    monkeypatch.delenv("ABSENT", raising=False)
    p = load_project(write_project(tmp_path, config=cfg))
    assert p.environment("local").variables == {"EXPECTED": "secret", "OTHER": "fallback"}


def test_env_interpolation_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("ABSENT", raising=False)
    cfg = CONFIG.replace("EXPECTED: ok", 'EXPECTED: "${env:ABSENT}"')
    project = load_project(write_project(tmp_path, config=cfg))
    assert project.environment("site").browser == "firefox"   # others stay usable
    with pytest.raises(ConfigError, match="'local': ABSENT"):
        project.environment("local")


def test_missing_variable_outside_environments_is_an_error(tmp_path, monkeypatch):
    monkeypatch.delenv("ABSENT", raising=False)
    cfg = CONFIG.replace("name: Demo", 'name: "${env:ABSENT}"')
    with pytest.raises(ConfigError, match="ABSENT"):
        load_project(write_project(tmp_path, config=cfg))


def test_unknown_environment(project_dir):
    with pytest.raises(ConfigError, match="Unknown environment"):
        load_project(project_dir).environment("prod")


def test_db_path_override(project_dir, monkeypatch, tmp_path):
    monkeypatch.setenv("KAIROTEST_DB", str(tmp_path / "shared.db"))
    assert load_project(project_dir).database == (tmp_path / "shared.db").resolve()
