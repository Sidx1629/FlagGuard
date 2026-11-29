
import json

import pytest

from flagguard.audit import AuditLogger


def record(
    logger,
    environment="Development",
    feature="dark_mode",
    previous=False,
    new=True,
    action="change",
    rollback_of=None,
):
    return logger.log_change(
        environment=environment,
        feature=feature,
        previous_state=previous,
        new_state=new,
        verified=True,
        action=action,
        rollback_of=rollback_of,
    )


def overwrite_event(logger, event):
    """Persist a modified event to the audit file."""
    logger.log_path.write_text(
        json.dumps(event) + "\n",
        encoding="utf-8",
    )


def test_audit_log_creates_file(tmp_path):
    path = tmp_path / "audit.jsonl"
    logger = AuditLogger(path)

    record(logger)

    assert path.exists()


def test_audit_record_contains_required_fields(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")

    event = record(logger)

    assert event["id"]
    assert event["schema_version"] == 1
    assert event["timestamp"]
    assert event["actor"]
    assert event["environment"] == "Development"
    assert event["feature"] == "dark_mode"
    assert event["previous_state"] is False
    assert event["new_state"] is True
    assert event["verified"] is True
    assert event["action"] == "change"
    assert event["rollback_of"] is None


def test_audit_ids_are_unique(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")

    first = record(logger)
    second = record(logger)

    assert first["id"] != second["id"]


def test_audit_log_appends_events(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")

    record(logger, previous=False, new=True)
    record(logger, previous=True, new=False)

    events = logger.read_events()

    assert len(events) == 2
    assert events[0]["new_state"] is True
    assert events[1]["new_state"] is False


def test_audit_history_returns_newest_first(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")

    first = record(logger, feature="dark_mode")
    second = record(logger, feature="new_checkout")

    events = logger.get_events()

    assert events[0]["id"] == second["id"]
    assert events[1]["id"] == first["id"]


def test_audit_filter_by_environment(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")

    record(logger, environment="Development")
    record(logger, environment="Production")

    events = logger.get_events(environment="production")

    assert len(events) == 1
    assert events[0]["environment"] == "Production"


def test_audit_filter_by_feature(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")

    record(logger, feature="dark_mode")
    record(logger, feature="new_checkout")

    events = logger.get_events(feature="DARK_MODE")

    assert len(events) == 1
    assert events[0]["feature"] == "dark_mode"


def test_find_event_by_id(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")
    created = record(logger)

    found = logger.find_event(created["id"])

    assert found is not None
    assert found["id"] == created["id"]


def test_find_unknown_event_returns_none(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")

    assert logger.find_event("unknown-id") is None


def test_rollback_event_references_original_event(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")

    original = record(logger)

    rollback = record(
        logger,
        previous=True,
        new=False,
        action="rollback",
        rollback_of=original["id"],
    )

    assert rollback["action"] == "rollback"
    assert rollback["rollback_of"] == original["id"]


def test_empty_history_returns_empty_list(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")

    assert logger.read_events() == []
    assert logger.get_events() == []


def test_corrupted_audit_record_raises_error(tmp_path):
    path = tmp_path / "audit.jsonl"
    logger = AuditLogger(path)

    # First line is a valid event.
    record(logger)

    # Second line contains malformed JSON.
    with path.open("a", encoding="utf-8") as file:
        file.write("not-json\n")

    with pytest.raises(ValueError, match="line 2"):
        logger.read_events()


def test_rejects_invalid_event_id(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")
    event = record(logger)

    event["id"] = "not-a-uuid"
    overwrite_event(logger, event)

    with pytest.raises(ValueError, match="invalid ID"):
        logger.read_events()


def test_rejects_invalid_boolean_state(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")
    event = record(logger)

    event["previous_state"] = "false"
    overwrite_event(logger, event)

    with pytest.raises(ValueError, match="invalid previous_state"):
        logger.read_events()


def test_rejects_unsupported_schema_version(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")
    event = record(logger)

    event["schema_version"] = 2
    overwrite_event(logger, event)

    with pytest.raises(ValueError, match="unsupported schema version"):
        logger.read_events()


def test_rejects_invalid_action(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")
    event = record(logger)

    event["action"] = "delete"
    overwrite_event(logger, event)

    with pytest.raises(ValueError, match="invalid action"):
        logger.read_events()


def test_rejects_invalid_rollback_reference(tmp_path):
    logger = AuditLogger(tmp_path / "audit.jsonl")
    event = record(logger)

    event["action"] = "rollback"
    event["rollback_of"] = "invalid-id"
    overwrite_event(logger, event)

    with pytest.raises(ValueError, match="invalid rollback reference"):
        logger.read_events()
