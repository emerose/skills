"""An unreadable .env (a sandbox may deny ~/.env) is skipped, not fatal."""
import importlib.util
from pathlib import Path

import pytest

SCRIPTS = {
    "bib": Path(__file__).resolve().parents[2] / "bibliographer" / "scripts" / "bib.py",
    "reg": Path(__file__).resolve().parents[2] / "regulator" / "scripts" / "reg.py",
}


@pytest.mark.parametrize("name", sorted(SCRIPTS))
def test_unreadable_dotenv_is_skipped(name, monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", SCRIPTS[name])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    home = tmp_path / "home"
    home.mkdir()
    denied = home / ".env"
    denied.write_text("DOTENV_PROBE=from_denied\n")
    readable = tmp_path / "lib"
    readable.mkdir()
    (readable / ".env").write_text("DOTENV_PROBE_OK=yes\n")
    real_read = Path.read_text

    def read_text(self, *args, **kwargs):
        if self == denied:
            raise PermissionError(1, "Operation not permitted", str(self))
        return real_read(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DOTENV_PROBE", raising=False)
    monkeypatch.delenv("DOTENV_PROBE_OK", raising=False)
    import os
    module._load_dotenv(readable)
    assert os.environ.get("DOTENV_PROBE_OK") == "yes"
    assert "DOTENV_PROBE" not in os.environ
    monkeypatch.delenv("DOTENV_PROBE_OK", raising=False)
