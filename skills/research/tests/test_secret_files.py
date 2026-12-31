"""The literature loader reads unset service keys from $ASSISTANT_SECRETS_DIR,
even when the variable it was asked for is already set."""
import os

from research import literature


def test_secret_file_is_read(monkeypatch, tmp_path):
    monkeypatch.setattr(os, "environ", {"ASSISTANT_SECRETS_DIR": str(tmp_path),
                                        "BIBLIOGRAPHER_HOME": str(tmp_path)})
    (tmp_path / "deepinfra-api-key").write_text("from-file\n")
    literature._load_dotenv_for("BIBLIOGRAPHER_HOME")
    assert os.environ["DEEPINFRA_API_KEY"] == "from-file"
