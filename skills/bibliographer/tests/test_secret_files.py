"""Each CLI reads an unset service key from $ASSISTANT_SECRETS_DIR; the order is
real environment, secret file, .env. The single-file scripts carry their own copy
of the loader, so every copy is exercised."""
import importlib.util
import os
from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parents[2]
SCRIPTS = {
    "bib": SKILLS / "bibliographer" / "scripts" / "bib.py",
    "reg": SKILLS / "regulator" / "scripts" / "reg.py",
    "stable": SKILLS / "stable" / "scripts" / "stable_cli.py",
}
KEYS = ("DEEPINFRA_API_KEY", "DATALAB_API_KEY", "S2_API_KEY",
        "OPENFDA_API_KEY", "STABLE_API_KEY")


@pytest.fixture
def env(monkeypatch, tmp_path):
    """An isolated environment, HOME and cwd; returns (secrets dir, cwd)."""
    fake = {k: v for k, v in os.environ.items()
            if k not in KEYS and k != "ASSISTANT_SECRETS_DIR"}
    monkeypatch.setattr(os, "environ", fake)
    secrets, work, home = tmp_path / "secrets", tmp_path / "work", tmp_path / "home"
    for d in (secrets, work, home):
        d.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.chdir(work)
    fake["ASSISTANT_SECRETS_DIR"] = str(secrets)
    return secrets, work


def _load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_secrets", SCRIPTS[name])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module._load_dotenv()


@pytest.mark.parametrize("name", sorted(SCRIPTS))
def test_environment_then_secret_file_then_dotenv(name, env):
    secrets, work = env
    os.environ["DEEPINFRA_API_KEY"] = "from-env"
    (secrets / "deepinfra-api-key").write_text("from-file\n")
    (secrets / "datalab-api-key").write_text("from-file\n\n")
    (secrets / "s2-api-key").write_text("")
    (secrets / "openfda-api-key").mkdir()  # unreadable as a file
    (secrets / "stable-api-key").write_bytes(b"\xff\xfe")
    (work / ".env").write_text("".join(f"{k}=from-dotenv\n" for k in KEYS))

    _load(name)

    assert os.environ["DEEPINFRA_API_KEY"] == "from-env"
    assert os.environ["DATALAB_API_KEY"] == "from-file\n"  # only one newline stripped
    for key in ("S2_API_KEY", "OPENFDA_API_KEY", "STABLE_API_KEY"):
        assert os.environ[key] == "from-dotenv"


@pytest.mark.parametrize("name", sorted(SCRIPTS))
def test_no_secrets_dir_changes_nothing(name, env):
    del os.environ["ASSISTANT_SECRETS_DIR"]
    _load(name)
    assert not set(KEYS) & set(os.environ)
