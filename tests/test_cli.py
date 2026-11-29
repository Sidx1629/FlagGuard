
import json
from unittest.mock import Mock

import pytest
from typer.testing import CliRunner

import flagguard.cli as cli
from flagguard.audit import AuditLogger
from flagguard.exceptions import (
    FlagGuardConnectionError,
    ResourceNotFoundError,
)

runner = CliRunner()


def mock_service(monkeypatch):
    service = Mock()
    monkeypatch.setattr(cli, "get_service", lambda: service)
    return service


def mock_audit_logger(monkeypatch, tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")
    monkeypatch.setattr(cli, "AuditLogger", lambda: logger)
    return logger


def make_event(
    logger,
    environment="Development",
    feature="dark_mode",
    previous=False,
    new=True,
    verified=True,
):
    return logger.log_change(
        environment=environment,
        feature=feature,
        previous_state=previous,
        new_state=new,
        verified=verified,
    )


def test_help():
    result = runner.invoke(cli.app, ["--help"])

    assert result.exit_code == 0
    for command in ["doctor", "environments", "flags", "enable",
                    "disable", "audit", "rollback"]:
        assert command in result.stdout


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
    service.get_status.side_effect = FlagGuardConnectionError("Unable to connect")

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

    result = runner.invoke(cli.app, ["get", "Development", "dark_mode"])

    assert result.exit_code == 0
    assert "dark_mode" in result.stdout
    assert "True" in result.stdout


def test_enable_confirmed(monkeypatch, tmp_path):
    service = mock_service(monkeypatch)
    mock_audit_logger(monkeypatch, tmp_path)

    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": False,
    }
    service.set_flag_state.return_value = {
        "enabled": True,
        "changed": True,
        "verified": True,
    }

    result = runner.invoke(
        cli.app, ["enable", "Development", "dark_mode"], input="y\n"
    )

    assert result.exit_code == 0
    service.set_flag_state.assert_called_once_with(
        "Development", "dark_mode", True, expected_current_state=False
    )
    assert "audit record saved" in result.stdout.lower()


def test_enable_cancelled(monkeypatch, tmp_path):
    service = mock_service(monkeypatch)
    mock_audit_logger(monkeypatch, tmp_path)

    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": False,
    }

    result = runner.invoke(
        cli.app, ["enable", "Development", "dark_mode"], input="n\n"
    )

    assert result.exit_code == 0
    assert "cancelled" in result.stdout.lower()
    service.set_flag_state.assert_not_called()


def test_disable_confirmed(monkeypatch, tmp_path):
    service = mock_service(monkeypatch)
    mock_audit_logger(monkeypatch, tmp_path)

    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": True,
    }
    service.set_flag_state.return_value = {
        "enabled": False,
        "changed": True,
        "verified": True,
    }

    result = runner.invoke(
        cli.app, ["disable", "Development", "dark_mode"], input="y\n"
    )

    assert result.exit_code == 0
    service.set_flag_state.assert_called_once_with(
        "Development", "dark_mode", False, expected_current_state=True
    )


def test_already_enabled_does_not_update(monkeypatch):
    service = mock_service(monkeypatch)

    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": True,
    }

    result = runner.invoke(
        cli.app, ["enable", "Development", "dark_mode"]
    )

    assert result.exit_code == 0
    assert "already" in result.stdout.lower()
    service.set_flag_state.assert_not_called()


def test_missing_flag_error(monkeypatch):
    service = mock_service(monkeypatch)
    service.get_flag.side_effect = ResourceNotFoundError("Feature not found")

    result = runner.invoke(
        cli.app, ["get", "Development", "unknown_flag"]
    )

    assert result.exit_code == 1
    assert "error" in result.stdout.lower()


# ---------------- AUDIT HISTORY TESTS ----------------


def test_audit_empty_history(monkeypatch, tmp_path):
    mock_audit_logger(monkeypatch, tmp_path)

    result = runner.invoke(cli.app, ["audit"])

    assert result.exit_code == 0
    assert "no audit records" in result.stdout.lower()


def test_audit_displays_events(monkeypatch, tmp_path):
    logger = mock_audit_logger(monkeypatch, tmp_path)
    make_event(logger)

    result = runner.invoke(cli.app, ["audit"])

    assert result.exit_code == 0
    assert "dark_mode" in result.stdout
    assert "Development" in result.stdout


def test_audit_environment_filter(monkeypatch, tmp_path):
    logger = mock_audit_logger(monkeypatch, tmp_path)
    make_event(logger, environment="Development")
    make_event(logger, environment="Production")

    result = runner.invoke(
        cli.app, ["audit", "--environment", "Production"]
    )

    assert result.exit_code == 0
    assert "Production" in result.stdout
    assert "Development" not in result.stdout


def test_audit_feature_filter(monkeypatch, tmp_path):
    logger = mock_audit_logger(monkeypatch, tmp_path)
    make_event(logger, feature="dark_mode")
    make_event(logger, feature="new_checkout")

    result = runner.invoke(
        cli.app, ["audit", "--feature", "dark_mode"]
    )

    assert result.exit_code == 0
    assert "dark_mode" in result.stdout
    assert "new_checkout" not in result.stdout


# ---------------- ROLLBACK TESTS ----------------


def test_rollback_success(monkeypatch, tmp_path):
    service = mock_service(monkeypatch)
    logger = mock_audit_logger(monkeypatch, tmp_path)

    original = make_event(
        logger,
        previous=False,
        new=True,
    )

    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": True,
    }
    service.set_flag_state.return_value = {
        "enabled": False,
        "changed": True,
        "verified": True,
    }

    result = runner.invoke(
        cli.app, ["rollback", original["id"]], input="y\n"
    )

    assert result.exit_code == 0
    service.set_flag_state.assert_called_once_with(
        "Development", "dark_mode", False, expected_current_state=True
    )

    events = logger.read_events()
    assert len(events) == 2
    assert events[-1]["action"] == "rollback"
    assert events[-1]["rollback_of"] == original["id"]


def test_rollback_unknown_event(monkeypatch, tmp_path):
    mock_audit_logger(monkeypatch, tmp_path)
    service = mock_service(monkeypatch)

    result = runner.invoke(cli.app, ["rollback", "unknown-id"])

    assert result.exit_code == 1
    assert "not found" in result.stdout.lower()
    service.set_flag_state.assert_not_called()


def test_rollback_unverified_event(monkeypatch, tmp_path):
    logger = mock_audit_logger(monkeypatch, tmp_path)
    service = mock_service(monkeypatch)

    event = make_event(logger, verified=False)

    result = runner.invoke(cli.app, ["rollback", event["id"]])

    assert result.exit_code == 1
    assert "unverified" in result.stdout.lower()
    service.set_flag_state.assert_not_called()


def test_rollback_rejects_older_event(monkeypatch, tmp_path):
    logger = mock_audit_logger(monkeypatch, tmp_path)
    service = mock_service(monkeypatch)

    first = make_event(logger, previous=False, new=True)
    make_event(logger, previous=True, new=False)

    result = runner.invoke(cli.app, ["rollback", first["id"]])

    assert result.exit_code == 1
    assert "newer change" in result.stdout.lower()
    service.set_flag_state.assert_not_called()


def test_rollback_rejects_current_state_mismatch(monkeypatch, tmp_path):
    logger = mock_audit_logger(monkeypatch, tmp_path)
    service = mock_service(monkeypatch)

    event = make_event(logger, previous=False, new=True)

    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": False,
    }

    result = runner.invoke(cli.app, ["rollback", event["id"]])

    assert result.exit_code == 1
    assert "differs from the audit record" in result.stdout.lower()
    service.set_flag_state.assert_not_called()


def test_rollback_cancelled(monkeypatch, tmp_path):
    logger = mock_audit_logger(monkeypatch, tmp_path)
    service = mock_service(monkeypatch)

    event = make_event(logger, previous=False, new=True)

    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": True,
    }

    result = runner.invoke(
        cli.app, ["rollback", event["id"]], input="n\n"
    )

    assert result.exit_code == 0
    assert "cancelled" in result.stdout.lower()
    service.set_flag_state.assert_not_called()


def test_production_rollback_requires_exact_confirmation(monkeypatch, tmp_path):
    logger = mock_audit_logger(monkeypatch, tmp_path)
    service = mock_service(monkeypatch)

    event = make_event(
        logger,
        environment="Production",
        previous=False,
        new=True,
    )

    service.get_flag.return_value = {
        "environment": "Production",
        "feature": "dark_mode",
        "enabled": True,
    }

    result = runner.invoke(
        cli.app, ["rollback", event["id"]], input="y\n"
    )

    assert result.exit_code == 0
    assert "incorrect confirmation" in result.stdout.lower()
    service.set_flag_state.assert_not_called()


def test_production_rollback_confirmed(monkeypatch, tmp_path):
    logger = mock_audit_logger(monkeypatch, tmp_path)
    service = mock_service(monkeypatch)

    event = make_event(
        logger,
        environment="Production",
        previous=False,
        new=True,
    )

    service.get_flag.return_value = {
        "environment": "Production",
        "feature": "dark_mode",
        "enabled": True,
    }
    service.set_flag_state.return_value = {
        "enabled": False,
        "changed": True,
        "verified": True,
    }

    result = runner.invoke(
        cli.app,
        ["rollback", event["id"]],
        input="Production\n",
    )

    assert result.exit_code == 0
    service.set_flag_state.assert_called_once_with(
        "Production", "dark_mode", False, expected_current_state=True
    )


def test_rollback_service_error(monkeypatch, tmp_path):
    logger = mock_audit_logger(monkeypatch, tmp_path)
    service = mock_service(monkeypatch)

    event = make_event(logger)

    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": True,
    }
    service.set_flag_state.side_effect = ResourceNotFoundError("Not found")

    result = runner.invoke(
        cli.app, ["rollback", event["id"]], input="y\n"
    )

    assert result.exit_code == 1
    assert "rollback error" in result.stdout.lower()


def test_change_flag_no_audit_when_changed_false(monkeypatch, tmp_path):
    service = mock_service(monkeypatch)
    logger = mock_audit_logger(monkeypatch, tmp_path)

    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": False,
    }
    service.set_flag_state.return_value = {
        "enabled": True,
        "changed": False,
        "verified": True,
    }

    result = runner.invoke(
        cli.app, ["enable", "Development", "dark_mode"], input="y\n"
    )

    assert result.exit_code == 0
    assert "no change applied" in result.stdout.lower()
    assert logger.read_events() == []


def test_rollback_no_audit_when_changed_false(monkeypatch, tmp_path):
    service = mock_service(monkeypatch)
    logger = mock_audit_logger(monkeypatch, tmp_path)
    event = make_event(logger, previous=False, new=True)

    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": True,
    }
    service.set_flag_state.return_value = {
        "enabled": False,
        "changed": False,
        "verified": True,
    }

    result = runner.invoke(cli.app, ["rollback", event["id"]], input="y\n")

    assert result.exit_code == 0
    assert "no change applied" in result.stdout.lower()
    assert len(logger.read_events()) == 1


def test_production_lowercase_arg_uses_canonical_name_and_audit(
    monkeypatch, tmp_path
):
    service = mock_service(monkeypatch)
    logger = mock_audit_logger(monkeypatch, tmp_path)

    service.get_flag.return_value = {
        "environment": "Production",
        "feature": "dark_mode",
        "enabled": False,
    }
    service.set_flag_state.return_value = {
        "enabled": True,
        "changed": True,
        "verified": True,
    }

    result = runner.invoke(
        cli.app, ["enable", "production", "DARK_MODE"], input="Production\n"
    )

    assert result.exit_code == 0
    service.set_flag_state.assert_called_once_with(
        "Production", "dark_mode", True, expected_current_state=False
    )
    events = logger.read_events()
    assert len(events) == 1
    assert events[0]["environment"] == "Production"
    assert events[0]["feature"] == "dark_mode"


def test_production_enable_rejects_wrong_confirmation(monkeypatch, tmp_path):
    service = mock_service(monkeypatch)
    mock_audit_logger(monkeypatch, tmp_path)

    service.get_flag.return_value = {
        "environment": "Production",
        "feature": "dark_mode",
        "enabled": False,
    }

    result = runner.invoke(
        cli.app, ["enable", "production", "dark_mode"], input="production\n"
    )

    assert result.exit_code == 0
    assert "incorrect confirmation" in result.stdout.lower()
    service.set_flag_state.assert_not_called()


def test_production_rollback_shows_warning_and_uses_canonical_name(
    monkeypatch, tmp_path
):
    service = mock_service(monkeypatch)
    logger = mock_audit_logger(monkeypatch, tmp_path)
    event = make_event(logger, environment="production", previous=False, new=True)

    service.get_flag.return_value = {
        "environment": "Production",
        "feature": "dark_mode",
        "enabled": True,
    }
    service.set_flag_state.return_value = {
        "enabled": False,
        "changed": True,
        "verified": True,
    }

    result = runner.invoke(
        cli.app, ["rollback", event["id"]], input="Production\n"
    )

    assert result.exit_code == 0
    assert "warning: you are rolling back a production flag" in result.stdout.lower()
    events = logger.read_events()
    assert events[-1]["environment"] == "Production"


def test_rollback_audit_write_failure_warns_without_false_failure(
    monkeypatch, tmp_path
):
    service = mock_service(monkeypatch)
    logger = mock_audit_logger(monkeypatch, tmp_path)
    event = make_event(logger, previous=False, new=True)

    service.get_flag.return_value = {
        "environment": "Development",
        "feature": "dark_mode",
        "enabled": True,
    }
    service.set_flag_state.return_value = {
        "enabled": False,
        "changed": True,
        "verified": True,
    }
    monkeypatch.setattr(logger, "log_change", Mock(side_effect=OSError("disk full")))

    result = runner.invoke(cli.app, ["rollback", event["id"]], input="y\n")

    assert result.exit_code == 0
    assert "rollback was verified" in result.stdout.lower()
    assert "audit record could not be saved" in result.stdout.lower()
    assert "rollback error" not in result.stdout.lower()


def test_cli_escapes_rich_markup_in_untrusted_names(monkeypatch):
    service = mock_service(monkeypatch)
    service.list_flags.return_value = [
        {"id": 1, "name": "[bold red]evil_flag[/bold red]"}
    ]

    result = runner.invoke(cli.app, ["flags"])

    assert result.exit_code == 0
    assert "[bold red]evil_flag[/bold red]" in result.stdout
