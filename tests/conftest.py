import os
import pytest


@pytest.fixture(autouse=True)
def mock_env(tmp_path, monkeypatch):
    """Every test runs in the mock profile with an isolated data directory."""
    monkeypatch.setenv("COMPARSA_PROFILE", "mock")
    monkeypatch.setenv("COMPARSA_DATA_DIR", str(tmp_path / "data"))
    from comparsa import settings
    settings.reset()
    yield
    settings.reset()
