import pytest

from src.config import ENV_OVERRIDES


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """Las pruebas no dependen del formato ni de los ajustes con los que se lance el workflow."""
    for name in (*ENV_OVERRIDES, "DRY_RUN"):
        monkeypatch.delenv(name, raising=False)
