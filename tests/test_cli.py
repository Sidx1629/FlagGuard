
from unittest.mock import Mock

from typer.testing import CliRunner

import flagguard.cli as cli
from flagguard.exceptions import (
    FlagGuardConnectionError,
    ResourceNotFoundError,
)

runner = CliRunner()


def mock_service(monkeypatch):
    service = Mock()
    monkeypatch.setattr(cli, "get_service", lambda: service)
    return service


def test_help():
    result = runner.invoke(cli.app, ["--help"])

    assert result.exit_code == 0
    assert "doctor" in result.stdout
    assert "environments" in result.stdout
    assert "flags" in result.stdout
    assert "enable" in result.stdout
    assert "disable" in result.stdout


def test_doctor_success(monkeypatch):
    service = mock_service(monkeypatch)
    service.get_status.return_value = {"connected": True}

    result = runner.invoke(cli.app, ["doctor"])

    assert result.exit_code == 0
    assert "connection successful" in result.stdout.lower()


def test_doctor_connection_failure(monkeypatch):
    service = mock_service(monkeypatch)
    service.get_status.return_value = {"connected": False}

    result = runner.invoke(cli.app, ["doctor"])

    assert result.exit_code == 1
    assert "unreachable" in result.stdout.lower()


def test_doctor_api_exception(monkeypatch):
    service = mock_service(monkeypatch)
    service.get_status.side_effect = FlagGuardConnectionError(
        "Unable to connect"
    )

    result = runner.invoke(cli.app, ["doctor"])

    assert result.exit_code == 1
    assert "error" in result.stdout.lower()


def test_list_environments(monkeypatch):
    service = mock_service(monkeypatch)
    service.list_environments.return_value = [
        {"id": 1, "name": "Development"},
        {"id": 2, "name": "Production"},
    ]

    result = runner.invoke(cli.app, ["environments"])

    assert result.exit_code == 0
    assert "Development" in result.stdout
    assert "Production" in result.stdout


def test_list_flags(monkeypatch):
    service = mock_service(monkeypatch)
    service.list_flags.return_value = [
        {"id": 1, "name": "new_checkout"},
        {"id": 2, "name": "dark_mode"},
    ]

    result = runner.invoke(cli.app, ["flags"])

    assert result.exit_code == 0
    assert "new_checkout" in result.stdout
    assert "dark_mode" in result.stdout


def test_get_flag(monkeypatch):
    service = mock_service(monkeypatch)
    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": True,
        "feature_state_id": 3,
    }

    result = runner.invoke(
        cli.app,
        ["get", "Development", "dark_mode"],
    )

    assert result.exit_code == 0
    assert "dark_mode" in result.stdout
    assert "True" in result.stdout


def test_enable_confirmed(monkeypatch):
    service = mock_service(monkeypatch)
    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": False,
        "feature_state_id": 3,
    }
    service.set_flag_state.return_value = {
        "enabled": True,
        "changed": True,
        "verified": True,
    }

    result = runner.invoke(
        cli.app,
        ["enable", "Development", "dark_mode"],
        input="y\n",
    )

    assert result.exit_code == 0
    service.set_flag_state.assert_called_once_with(
        "Development", "dark_mode", True
    )
    assert "verified successfully" in result.stdout.lower()


def test_enable_cancelled(monkeypatch):
    service = mock_service(monkeypatch)
    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": False,
        "feature_state_id": 3,
    }

    result = runner.invoke(
        cli.app,
        ["enable", "Development", "dark_mode"],
        input="n\n",
    )

    assert result.exit_code == 0
    assert "cancelled" in result.stdout.lower()
    service.set_flag_state.assert_not_called()


def test_disable_confirmed(monkeypatch):
    service = mock_service(monkeypatch)
    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": True,
        "feature_state_id": 3,
    }
    service.set_flag_state.return_value = {
        "enabled": False,
        "changed": True,
        "verified": True,
    }

    result = runner.invoke(
        cli.app,
        ["disable", "Development", "dark_mode"],
        input="y\n",
    )

    assert result.exit_code == 0
    service.set_flag_state.assert_called_once_with(
        "Development", "dark_mode", False
    )


def test_already_enabled_does_not_update(monkeypatch):
    service = mock_service(monkeypatch)
    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": True,
        "feature_state_id": 3,
    }

    result = runner.invoke(
        cli.app,
        ["enable", "Development", "dark_mode"],
    )

    assert result.exit_code == 0
    assert "already" in result.stdout.lower()
    service.set_flag_state.assert_not_called()


def test_missing_flag_error(monkeypatch):
    service = mock_service(monkeypatch)
    service.get_flag.side_effect = ResourceNotFoundError(
        "Feature not found"
    )

    result = runner.invoke(
        cli.app,
        ["get", "Development", "unknown_flag"],
    )

    assert result.exit_code == 1
    assert "error" in result.stdout.lower()
