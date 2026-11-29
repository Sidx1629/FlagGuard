import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
from .client import FlagsmithClient

_UNSET = object()


def get_default_config_path() -> Path:
    return Path.home() / ".config" / "flagguard" / "config.toml"


def _validate_positive_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def load_context(config_path: Path | None = None) -> dict[str, int | None]:
    path = config_path or get_default_config_path()
    if not path.exists():
        return {"organisation_id": None, "project_id": None}

    try:
        raw = path.read_text(encoding="utf-8")
        data = tomllib.loads(raw)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"Invalid FlagGuard configuration file: {path}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"Invalid FlagGuard configuration file: {path}")

    organisation_id = data.get("organisation_id")
    if organisation_id is not None:
        organisation_id = _validate_positive_int(
            organisation_id, "organisation_id"
        )

    project_id = data.get("project_id")
    if project_id is not None:
        project_id = _validate_positive_int(project_id, "project_id")

    return {
        "organisation_id": organisation_id,
        "project_id": project_id,
    }


def save_context(
    organisation_id: int | None | object = _UNSET,
    project_id: int | None | object = _UNSET,
    config_path: Path | None = None,
) -> Path:
    path = config_path or get_default_config_path()
    current = load_context(path)

    new_org_id = (
        current["organisation_id"]
        if organisation_id is _UNSET
        else organisation_id
    )
    new_project_id = (
        current["project_id"] if project_id is _UNSET else project_id
    )

    if new_org_id is not None:
        new_org_id = _validate_positive_int(new_org_id, "organisation_id")
    if new_project_id is not None:
        new_project_id = _validate_positive_int(new_project_id, "project_id")

    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass

    lines = []
    if new_org_id is not None:
        lines.append(f"organisation_id = {new_org_id}")
    if new_project_id is not None:
        lines.append(f"project_id = {new_project_id}")

    content = ("\n".join(lines) + "\n") if lines else ""
    path.write_text(content, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass

    return path


@dataclass
class FlagGuardConfig:
    api_url: str
    api_key: str = field(repr=False)
    project_id: int | None = None
    organisation_id: int | None = None
    config_path: Path | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls, config_path: Path | None = None):
        load_dotenv()

        api_url = (os.getenv("FLAGSMITH_API_URL") or "").strip()
        api_key = (os.getenv("FLAGSMITH_API_KEY") or "").strip()
        project_id_raw = os.getenv("FLAGSMITH_PROJECT_ID")

        if not api_url:
            raise ValueError("FLAGSMITH_API_URL is missing")

        parsed_url = urlparse(api_url)
        if (
            parsed_url.scheme not in {"http", "https"}
            or not parsed_url.netloc
            or not parsed_url.hostname
        ):
            raise ValueError(
                "FLAGSMITH_API_URL must be a valid HTTP or HTTPS URL"
            )

        if not api_key:
            raise ValueError("FLAGSMITH_API_KEY is missing")

        resolved_config_path = config_path or get_default_config_path()
        context = load_context(resolved_config_path)

        if project_id_raw is not None:
            try:
                project_id = int(project_id_raw.strip())
            except ValueError as exc:
                raise ValueError("FLAGSMITH_PROJECT_ID must be an integer") from exc

            if project_id <= 0:
                raise ValueError("FLAGSMITH_PROJECT_ID must be positive")
        else:
            project_id = context["project_id"]

        return cls(
            api_url=api_url.rstrip("/"),
            api_key=api_key,
            project_id=project_id,
            organisation_id=context["organisation_id"],
            config_path=resolved_config_path,
        )

    def get_client(self) -> FlagsmithClient:
        return FlagsmithClient(self.api_url, self.api_key)