import os

import pytest

os.environ["ALLOWED_HOSTS"] = "testserver"  # what TestClient calls itself; read when app.main is imported


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    """Tests never read the real parsed data in <repo>/data."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    return tmp_path / "data"
