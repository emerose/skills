"""`scripts/claims.py` runs a claims suite with the package on sys.path instead of an
editable install, so nothing is written into the skills folder."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SCRIPT = SKILL / "scripts" / "claims.py"


def _load():
    spec = importlib.util.spec_from_file_location("claims_script", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _header_deps() -> list[str]:
    block = re.search(r"^# /// script\n(.*?)^# ///$", SCRIPT.read_text(), re.S | re.M).group(1)
    meta = tomllib.loads("\n".join(line[2:] for line in block.splitlines()))
    return meta["dependencies"]


def test_header_carries_the_same_runtime_as_pyproject():
    project = tomllib.loads((SKILL / "pyproject.toml").read_text())["project"]
    assert sorted(_header_deps()) == sorted(project["dependencies"])


def test_plugin_is_not_loaded_twice(monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod, "_registered_plugins", lambda: set())
    assert mod.plugin_args()[:2] == ["-p", "scientist.grounding.plugin"]
    monkeypatch.setattr(mod, "_registered_plugins",
                        lambda: {"scientist.grounding.plugin", "research.plugin"})
    assert mod.plugin_args() == []


def test_runs_a_claim_and_writes_the_report(tmp_path):
    exp = tmp_path / "K1-000000 - Pilot"
    (exp / "data").mkdir(parents=True)
    (exp / "analysis" / "claims").mkdir(parents=True)
    (exp / "experiment.yml").write_text("exp_id: K1-000000\nname: Pilot\n")
    (exp / "data" / "t.csv").write_text("animal,knockdown\nA1,40\nA2,60\n")
    (exp / "analysis" / "claims" / "test_pilot.py").write_text(
        "from grounding import evidence, kind, statement, strength\n\n\n"
        "@kind('result')\n@strength('moderate')\n"
        "def test_mean_knockdown(experiment):\n"
        "    statement('Mean knockdown in the pilot was 50%.')\n"
        "    mean = experiment.t['knockdown'].mean()\n"
        "    evidence(mean=float(mean))\n"
        "    assert mean == 50\n")
    env = {**os.environ, "SCIENTIST_HOME": str(tmp_path)}
    env.pop("GROUNDING_ROOT", None)
    done = subprocess.run(
        [sys.executable, str(SCRIPT), str(exp / "analysis" / "claims"),
         "--grounding-out", str(exp / "analysis"), "-q", "-p", "no:cacheprovider"],
        cwd=tmp_path, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    report = json.loads((exp / "analysis" / "grounding_report.json").read_text())
    claims = report["claims"] if isinstance(report, dict) else report
    assert len(claims) == 1
