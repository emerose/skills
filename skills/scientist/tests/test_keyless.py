"""Without an embedding key, `sci` list/search/query still read the store (query
falls back to full-text and says so), and secret files supply the key."""
import asyncio
import json
import os
from pathlib import Path

import pytest

pytest.importorskip("libkit")

from libkit import Library  # noqa: E402

from scientist.store import cli  # noqa: E402
from scientist.store._cli_common import _load_dotenv  # noqa: E402
from scientist.store._store import Store  # noqa: E402
from test_readonly import _cfg  # noqa: E402


@pytest.fixture
def keyless(monkeypatch, tmp_path):
    """A small synthetic store, then an environment with no key and no .env."""
    (tmp_path / ".scientist").mkdir()

    async def seed():
        store = Store(tmp_path, Library(_cfg(tmp_path, read_only=False)))
        try:
            await store.upsert_experiment({"exp_id": "K1-000000", "name": "Zebrafish pilot"})
        finally:
            await store.close()

    asyncio.run(seed())
    drop = ("DEEPINFRA_API_KEY", "ASSISTANT_SECRETS_DIR", "SCIENTIST_EMBEDDING",
            "SCIENTIST_EMBED_MODEL")
    monkeypatch.setattr(os, "environ",
                        {k: v for k, v in os.environ.items() if k not in drop})
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _sci(home, *argv):
    import argparse

    parser = argparse.ArgumentParser()
    cli.register(parser.add_subparsers(dest="cmd"))
    cli.dispatch(parser.parse_args([*argv, "--home", str(home)]))


@pytest.mark.parametrize("argv", [["list"], ["search", "zebrafish"]])
def test_list_and_search_need_no_key(keyless, capsys, argv):
    _sci(keyless, *argv)
    out, err = capsys.readouterr()
    assert "K1-000000" in out
    assert err == ""


def test_query_falls_back_to_full_text_and_says_so(keyless, capsys):
    _sci(keyless, "query", "zebrafish", "--json")
    out, err = capsys.readouterr()
    hits = json.loads(out)
    assert [(h["exp_id"], h["mode"]) for h in hits] == [("K1-000000", "fts")]
    assert "DEEPINFRA_API_KEY" in err


def test_writes_still_require_the_key(keyless):
    with pytest.raises(RuntimeError, match="DEEPINFRA_API_KEY"):
        Store.open(keyless)


def test_secret_file_supplies_the_key(keyless):
    (keyless / "deepinfra-api-key").write_text("synthetic\n")
    os.environ["ASSISTANT_SECRETS_DIR"] = str(keyless)
    (keyless / ".env").write_text("DEEPINFRA_API_KEY=from-dotenv\n")
    _load_dotenv(keyless)
    assert os.environ["DEEPINFRA_API_KEY"] == "synthetic"
