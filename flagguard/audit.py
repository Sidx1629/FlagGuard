
import getpass
import json
import uuid

from datetime import datetime, timezone
from pathlib import Path


class AuditLogger:
    def __init__(self, log_path: Path | None = None) -> None:
        self.log_path = log_path or (
            Path.home() / ".local" / "state" / "flagguard" / "audit.jsonl"
        )

    def log_change(
        self,
        environment: str,
        feature: str,
        previous_state: bool,
        new_state: bool,
        verified: bool,
        action: str = "change",
        rollback_of: str | None = None,
    ) -> dict:
        event = {
            "id": str(uuid.uuid4()),
            "schema_version": 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor": getpass.getuser(),
            "action": action,
            "environment": environment,
            "feature": feature,
            "previous_state": previous_state,
            "new_state": new_state,
            "verified": verified,
            "rollback_of": rollback_of,
        }

        self.log_path.parent.mkdir(parents=True, exist_ok=True)

        with self.log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(event) + "\n")

        return event

    
    def _validate_event(self, event: dict, line_number: int) -> None:
        required_fields = {
            "id",
            "schema_version",
            "timestamp",
            "actor",
            "action",
            "environment",
            "feature",
            "previous_state",
            "new_state",
            "verified",
            "rollback_of",
        }

        if not required_fields.issubset(event):
            raise ValueError(
                f"Invalid audit record at line {line_number}: missing fields"
            )

        try:
            uuid.UUID(event["id"])
        except (ValueError, TypeError, AttributeError):
            raise ValueError(
                f"Invalid audit record at line {line_number}: invalid ID"
            )

        if type(event["schema_version"]) is not int or event["schema_version"] != 1:
            raise ValueError(
                f"Invalid audit record at line {line_number}: unsupported schema version"
            )

        for field in ("timestamp", "actor", "environment", "feature"):
            if not isinstance(event[field], str) or not event[field].strip():
                raise ValueError(
                    f"Invalid audit record at line {line_number}: invalid {field}"
                )

        for field in ("previous_state", "new_state", "verified"):
            if type(event[field]) is not bool:
                raise ValueError(
                    f"Invalid audit record at line {line_number}: invalid {field}"
                )

        try:
            datetime.fromisoformat(event["timestamp"])
        except ValueError:
            raise ValueError(
                f"Invalid audit record at line {line_number}: invalid timestamp"
            )       
        if event["action"] not in {"change", "rollback"}:
            raise ValueError(
                f"Invalid audit record at line {line_number}: invalid action"
            )

        rollback_of = event["rollback_of"]

        if event["action"] == "change" and rollback_of is not None:
            raise ValueError(
                f"Invalid audit record at line {line_number}: change cannot reference rollback"
            )

        if event["action"] == "rollback":
            try:
                uuid.UUID(rollback_of)
            except (ValueError, TypeError, AttributeError):
                raise ValueError(
                    f"Invalid audit record at line {line_number}: invalid rollback reference"
                )


    def read_events(self) -> list[dict]:
        if not self.log_path.exists():
            return []

        events = []

        with self.log_path.open("r", encoding="utf-8") as log_file:
            for line_number, line in enumerate(log_file, start=1):
                if not line.strip():
                    continue

                try:
                    event = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Invalid audit record at line {line_number}"
                    ) from exc

                if not isinstance(event, dict):
                    raise ValueError(
                        f"Invalid audit record at line {line_number}"
                    )

                self._validate_event(event, line_number)
                events.append(event)

        return events

    def find_event(self, event_id: str) -> dict | None:
        for event in self.read_events():
            if event.get("id") == event_id:
                return event

        return None

    def get_events(
        self,
        environment: str | None = None,
        feature: str | None = None,
    ) -> list[dict]:
        events = self.read_events()

        if environment:
            events = [
                event for event in events
                if event.get("environment", "").casefold()
                == environment.casefold()
            ]

        if feature:
            events = [
                event for event in events
                if event.get("feature", "").casefold()
                == feature.casefold()
            ]

        return list(reversed(events))
