
import os
import stat
from pathlib import Path
import pytest

from flagguard.config import FlagGuardConfig, load_context, save_context


def isolate_env(monkeypatch, tmp_path=None):
    monkeypatch.delenv("FLAGSMITH_API_URL", raising=False)
    monkeypatch.delenv("FLAGSMITH_API_KEY", raising=False)
    monkeypatch.delenv("FLAGSMITH_PROJECT_ID", raising=False)
    monkeypatch.setattr("flagguard.config.load_dotenv", lambda: None)
    target = (
        tmp_path / "config.toml"
        if tmp_path is not None
        else Path("/tmp/flagguard-nonexistent-test-config/config.toml")
    )
    monkeypatch.setattr("flagguard.config.get_default_config_path", lambda: target)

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


def test_default_project_id(monkeypatch, tmp_path):
    isolate_env(monkeypatch, tmp_path)
    monkeypatch.setenv("FLAGSMITH_API_URL", "http://localhost:8000")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "test-api-key")
    monkeypatch.delenv("FLAGSMITH_PROJECT_ID", raising=False)

    config = FlagGuardConfig.from_env()

    assert config.project_id is None
    assert config.organisation_id is None


def test_api_url_trailing_slash_removed(monkeypatch):
    isolate_env(monkeypatch)
    monkeypatch.setenv("FLAGSMITH_API_URL", "http://localhost:8000/")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "test-api-key")
    monkeypatch.setenv("FLAGSMITH_PROJECT_ID", "1")

    config = FlagGuardConfig.from_env()

    assert config.api_url == "http://localhost:8000"


def test_config_repr_excludes_api_key(monkeypatch):
    isolate_env(monkeypatch)
    monkeypatch.setenv("FLAGSMITH_API_URL", "http://localhost:8000")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "super-secret-api-key")
    monkeypatch.setenv("FLAGSMITH_PROJECT_ID", "1")

    config = FlagGuardConfig.from_env()

    assert "super-secret-api-key" not in repr(config)


def test_whitespace_api_url_rejected(monkeypatch):
    isolate_env(monkeypatch)
    monkeypatch.setenv("FLAGSMITH_API_URL", "   ")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "test-api-key")

    with pytest.raises(ValueError, match="FLAGSMITH_API_URL"):
        FlagGuardConfig.from_env()


def test_whitespace_api_key_rejected(monkeypatch):
    isolate_env(monkeypatch)
    monkeypatch.setenv("FLAGSMITH_API_URL", "http://localhost:8000")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "   ")

    with pytest.raises(ValueError, match="FLAGSMITH_API_KEY"):
        FlagGuardConfig.from_env()


@pytest.mark.parametrize("bad_url", ["ftp://localhost:8000", "localhost:8000", "http://"])
def test_invalid_api_url_scheme_or_host_rejected(monkeypatch, bad_url):
    isolate_env(monkeypatch)
    monkeypatch.setenv("FLAGSMITH_API_URL", bad_url)
    monkeypatch.setenv("FLAGSMITH_API_KEY", "test-api-key")

    with pytest.raises(ValueError, match="valid HTTP or HTTPS URL"):
        FlagGuardConfig.from_env()


def test_local_http_url_remains_valid(monkeypatch):
    isolate_env(monkeypatch)
    monkeypatch.setenv("FLAGSMITH_API_URL", "  http://localhost:8000/  ")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "  test-api-key  ")

    config = FlagGuardConfig.from_env()

    assert config.api_url == "http://localhost:8000"
    assert config.api_key == "test-api-key"


def test_save_and_load_context_with_restrictive_permissions_and_no_secrets(
    monkeypatch, tmp_path
):
    isolate_env(monkeypatch, tmp_path)
    config_file = tmp_path / "nested" / "config.toml"

    save_context(organisation_id=2, project_id=5, config_path=config_file)

    assert config_file.exists()
    content = config_file.read_text(encoding="utf-8")
    assert "organisation_id = 2" in content
    assert "project_id = 5" in content
    assert "api_key" not in content
    assert "api_url" not in content

    if os.name == "posix":
        mode = stat.S_IMODE(config_file.stat().st_mode)
        assert mode == 0o600

    loaded = load_context(config_file)
    assert loaded == {"organisation_id": 2, "project_id": 5}


def test_save_context_preserves_existing_values(tmp_path):
    config_file = tmp_path / "config.toml"
    save_context(organisation_id=10, project_id=20, config_path=config_file)

    save_context(project_id=30, config_path=config_file)
    assert load_context(config_file) == {"organisation_id": 10, "project_id": 30}

    save_context(organisation_id=11, config_path=config_file)
    assert load_context(config_file) == {"organisation_id": 11, "project_id": 30}


def test_load_context_missing_file_returns_none(tmp_path):
    assert load_context(tmp_path / "missing.toml") == {
        "organisation_id": None,
        "project_id": None,
    }


def test_load_context_malformed_toml_raises_value_error(tmp_path):
    bad_file = tmp_path / "config.toml"
    bad_file.write_text("organisation_id = [unclosed", encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid FlagGuard configuration file"):
        load_context(bad_file)


@pytest.mark.parametrize("content", ["project_id = 'abc'\n", "organisation_id = 0\n", "project_id = true\n"])
def test_load_context_invalid_ids_rejected(tmp_path, content):
    bad_file = tmp_path / "config.toml"
    bad_file.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match="positive integer"):
        load_context(bad_file)


def test_env_project_id_overrides_persisted_context(monkeypatch, tmp_path):
    isolate_env(monkeypatch, tmp_path)
    save_context(organisation_id=3, project_id=9, config_path=tmp_path / "config.toml")
    monkeypatch.setenv("FLAGSMITH_API_URL", "http://localhost:8000")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "test-api-key")
    monkeypatch.setenv("FLAGSMITH_PROJECT_ID", "42")

    config = FlagGuardConfig.from_env()

    assert config.organisation_id == 3
    assert config.project_id == 42
