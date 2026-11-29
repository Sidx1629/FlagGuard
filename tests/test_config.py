
import pytest

from flagguard.config import FlagGuardConfig

def isolate_env(monkeypatch):
    monkeypatch.delenv("FLAGSMITH_API_URL", raising=False)
    monkeypatch.delenv("FLAGSMITH_API_KEY", raising=False)
    monkeypatch.delenv("FLAGSMITH_PROJECT_ID", raising=False)
    monkeypatch.setattr("flagguard.config.load_dotenv", lambda: None)

def test_load_config_success(monkeypatch):
    isolate_env(monkeypatch)
    monkeypatch.setenv("FLAGSMITH_API_URL", "http://localhost:8000")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "test-api-key")
    monkeypatch.setenv("FLAGSMITH_PROJECT_ID", "42")

    config = FlagGuardConfig.from_env()

    assert config.api_url == "http://localhost:8000"
    assert config.api_key == "test-api-key"
    assert config.project_id == 42


def test_missing_api_url(monkeypatch):
    isolate_env(monkeypatch)
    monkeypatch.delenv("FLAGSMITH_API_URL", raising=False)
    monkeypatch.setenv("FLAGSMITH_API_KEY", "test-api-key")

    with pytest.raises(ValueError, match="FLAGSMITH_API_URL"):
        FlagGuardConfig.from_env()


def test_missing_api_key(monkeypatch):
    isolate_env(monkeypatch)
    monkeypatch.setenv("FLAGSMITH_API_URL", "http://localhost:8000")
    monkeypatch.delenv("FLAGSMITH_API_KEY", raising=False)

    with pytest.raises(ValueError, match="FLAGSMITH_API_KEY"):
        FlagGuardConfig.from_env()


def test_invalid_project_id(monkeypatch):
    isolate_env(monkeypatch)
    monkeypatch.setenv("FLAGSMITH_API_URL", "http://localhost:8000")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "test-api-key")
    monkeypatch.setenv("FLAGSMITH_PROJECT_ID", "invalid")

    with pytest.raises(ValueError, match="must be an integer"):
        FlagGuardConfig.from_env()


@pytest.mark.parametrize("project_id", ["0", "-1"])
def test_non_positive_project_id(monkeypatch, project_id):
    isolate_env(monkeypatch)
    monkeypatch.setenv("FLAGSMITH_API_URL", "http://localhost:8000")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "test-api-key")
    monkeypatch.setenv("FLAGSMITH_PROJECT_ID", project_id)

    with pytest.raises(ValueError, match="must be positive"):
        FlagGuardConfig.from_env()


def test_default_project_id(monkeypatch):
    isolate_env(monkeypatch)
    monkeypatch.setenv("FLAGSMITH_API_URL", "http://localhost:8000")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "test-api-key")
    monkeypatch.delenv("FLAGSMITH_PROJECT_ID", raising=False)

    config = FlagGuardConfig.from_env()

    assert config.project_id == 1


def test_api_url_trailing_slash_removed(monkeypatch):
    isolate_env(monkeypatch)
    monkeypatch.setenv("FLAGSMITH_API_URL", "http://localhost:8000/")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "test-api-key")
    monkeypatch.setenv("FLAGSMITH_PROJECT_ID", "1")

    config = FlagGuardConfig.from_env()

    assert config.api_url == "http://localhost:8000"
