import os
from dataclasses import dataclass, field
from urllib.parse import urlparse

from dotenv import load_dotenv
from .client import FlagsmithClient


@dataclass
class FlagGuardConfig:
    api_url: str
    api_key: str = field(repr=False)
    project_id: int

    @classmethod
    def from_env(cls):
        load_dotenv()

        api_url = (os.getenv("FLAGSMITH_API_URL") or "").strip()
        api_key = (os.getenv("FLAGSMITH_API_KEY") or "").strip()
        project_id_raw = os.getenv("FLAGSMITH_PROJECT_ID")
        project_id_str = "1" if project_id_raw is None else project_id_raw.strip()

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

        try:
            project_id = int(project_id_str)
        except ValueError as exc:
            raise ValueError("FLAGSMITH_PROJECT_ID must be an integer") from exc

        if project_id <= 0:
            raise ValueError("FLAGSMITH_PROJECT_ID must be positive")

        return cls(api_url.rstrip("/"), api_key, project_id)

    def get_client(self) -> FlagsmithClient:
        return FlagsmithClient(self.api_url, self.api_key)