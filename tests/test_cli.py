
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
    for command in [
        "doctor",
        "organisations",
        "organisation",
        "projects",
        "project",
        "environments",
        "flags",
        "enable",
        "disable",
        "audit",
        "rollback",
    ]:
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


# ---------------- ORGANISATION & PROJECT CONTEXT TESTS ----------------


def _setup_context_env(monkeypatch, tmp_path):
    monkeypatch.setenv("FLAGSMITH_API_URL", "http://localhost:8000")
    monkeypatch.setenv("FLAGSMITH_API_KEY", "test-api-key")
    monkeypatch.delenv("FLAGSMITH_PROJECT_ID", raising=False)
    monkeypatch.setattr("flagguard.config.load_dotenv", lambda: None)
    config_file = tmp_path / "config.toml"
    monkeypatch.setattr(
        "flagguard.config.get_default_config_path", lambda: config_file
    )
    return config_file


def test_organisations_lists_multiple(monkeypatch):
    service = mock_service(monkeypatch)
    service.list_organisations.return_value = [
        {"id": 1, "name": "Sid"},
        {"id": 2, "name": "Another Organisation"},
    ]

    result = runner.invoke(cli.app, ["organisations"])

    assert result.exit_code == 0
    assert "1. Sid (ID: 1)" in result.stdout
    assert "2. Another Organisation (ID: 2)" in result.stdout


def test_organisations_empty(monkeypatch):
    service = mock_service(monkeypatch)
    service.list_organisations.return_value = []

    result = runner.invoke(cli.app, ["organisations"])

    assert result.exit_code == 0
    assert "no organisations found" in result.stdout.lower()


def test_organisations_api_error(monkeypatch):
    service = mock_service(monkeypatch)
    service.list_organisations.side_effect = FlagGuardConnectionError("offline")

    result = runner.invoke(cli.app, ["organisations"])

    assert result.exit_code == 1
    assert "error" in result.stdout.lower()


def test_organisation_switch_selects_and_persists(monkeypatch, tmp_path):
    config_file = _setup_context_env(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "flagguard.client.FlagsmithClient.get_organisations",
        lambda self: [{"id": 1, "name": "Sid"}, {"id": 2, "name": "Other"}],
    )

    result = runner.invoke(cli.app, ["organisation", "switch"], input="2\n")

    assert result.exit_code == 0
    assert "Active organisation set to 'Other' (ID: 2)" in result.stdout
    assert "organisation_id = 2" in config_file.read_text(encoding="utf-8")


def test_organisation_switch_clears_incompatible_project(monkeypatch, tmp_path):
    from flagguard.config import load_context, save_context

    config_file = _setup_context_env(monkeypatch, tmp_path)
    save_context(organisation_id=1, project_id=10, config_path=config_file)

    monkeypatch.setattr(
        "flagguard.client.FlagsmithClient.get_organisations",
        lambda self: [{"id": 1, "name": "Sid"}, {"id": 2, "name": "Other"}],
    )
    monkeypatch.setattr(
        "flagguard.client.FlagsmithClient.get_projects",
        lambda self, org_id: [{"id": 20, "name": "payments"}],
    )

    result = runner.invoke(cli.app, ["organisation", "switch"], input="2\n")

    assert result.exit_code == 0
    assert "does not belong to this organisation" in result.stdout.lower()
    assert load_context(config_file) == {"organisation_id": 2, "project_id": None}


def test_organisation_switch_invalid_and_cancelled(monkeypatch, tmp_path):
    config_file = _setup_context_env(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "flagguard.client.FlagsmithClient.get_organisations",
        lambda self: [{"id": 1, "name": "Sid"}],
    )

    bad = runner.invoke(cli.app, ["organisation", "switch"], input="99\n")
    assert bad.exit_code == 1
    assert "invalid organisation selection" in bad.stdout.lower()
    assert not config_file.exists()

    cancelled = runner.invoke(cli.app, ["organisation", "switch"], input="q\n")
    assert cancelled.exit_code == 0
    assert "cancelled" in cancelled.stdout.lower()
    assert not config_file.exists()


def test_projects_and_project_switch_flow(monkeypatch, tmp_path):
    from flagguard.config import load_context, save_context

    config_file = _setup_context_env(monkeypatch, tmp_path)

    # Without organisation configured, projects and project switch fail cleanly
    no_org = runner.invoke(cli.app, ["projects"])
    assert no_org.exit_code == 1
    assert "organisation switch" in no_org.stdout.lower()

    save_context(organisation_id=1, config_path=config_file)
    monkeypatch.setattr(
        "flagguard.client.FlagsmithClient.get_organisations",
        lambda self: [{"id": 1, "name": "Sid"}],
    )
    monkeypatch.setattr(
        "flagguard.client.FlagsmithClient.get_projects",
        lambda self, org_id: [
            {"id": 1, "name": "ecommerce"},
            {"id": 2, "name": "payments"},
        ],
    )

    listed = runner.invoke(cli.app, ["projects"])
    assert listed.exit_code == 0
    assert "Projects in Sid:" in listed.stdout
    assert "2. payments (ID: 2)" in listed.stdout

    switched = runner.invoke(cli.app, ["project", "switch"], input="2\n")
    assert switched.exit_code == 0
    assert "active project set to 'payments' (id: 2)" in switched.stdout.lower()
    assert load_context(config_file) == {"organisation_id": 1, "project_id": 2}


def test_projects_empty_and_invalid_selection(monkeypatch, tmp_path):
    from flagguard.config import save_context

    config_file = _setup_context_env(monkeypatch, tmp_path)
    save_context(organisation_id=1, config_path=config_file)
    monkeypatch.setattr(
        "flagguard.client.FlagsmithClient.get_organisations",
        lambda self: [{"id": 1, "name": "Sid"}],
    )
    monkeypatch.setattr(
        "flagguard.client.FlagsmithClient.get_projects",
        lambda self, org_id: [],
    )

    empty = runner.invoke(cli.app, ["projects"])
    assert empty.exit_code == 0
    assert "no projects found" in empty.stdout.lower()

    monkeypatch.setattr(
        "flagguard.client.FlagsmithClient.get_projects",
        lambda self, org_id: [{"id": 1, "name": "ecommerce"}],
    )
    bad = runner.invoke(cli.app, ["project", "switch"], input="5\n")
    assert bad.exit_code == 1
    assert "invalid project selection" in bad.stdout.lower()


def test_commands_fail_safely_when_no_project_configured(monkeypatch, tmp_path):
    _setup_context_env(monkeypatch, tmp_path)

    for cmd in [["environments"], ["flags"], ["get", "Development", "dark_mode"]]:
        result = runner.invoke(cli.app, cmd)
        assert result.exit_code == 1
        assert "project switch" in result.stdout.lower()


def test_changing_project_changes_subsequent_commands(monkeypatch, tmp_path):
    config_file = _setup_context_env(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "flagguard.client.FlagsmithClient.get_organisations",
        lambda self: [{"id": 1, "name": "Sid"}],
    )
    monkeypatch.setattr(
        "flagguard.client.FlagsmithClient.get_projects",
        lambda self, org_id: [
            {"id": 1, "name": "ecommerce"},
            {"id": 2, "name": "payments"},
        ],
    )
    monkeypatch.setattr(
        "flagguard.client.FlagsmithClient.get_features",
        lambda self, project_id: (
            [{"id": 10, "name": "cart_v2"}]
            if project_id == 1
            else [{"id": 20, "name": "instant_payouts"}]
        ),
    )

    assert runner.invoke(cli.app, ["organisation", "switch"], input="1\n").exit_code == 0
    assert runner.invoke(cli.app, ["project", "switch"], input="1\n").exit_code == 0
    res1 = runner.invoke(cli.app, ["flags"])
    assert "cart_v2" in res1.stdout

    assert runner.invoke(cli.app, ["project", "switch"], input="2\n").exit_code == 0
    res2 = runner.invoke(cli.app, ["flags"])
    assert "instant_payouts" in res2.stdout
    assert "cart_v2" not in res2.stdout
