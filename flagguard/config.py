import os
from dataclasses import dataclass

from dotenv import load_dotenv
from .client import FlagsmithClient


@dataclass
class FlagGuardConfig:
    api_url: str
    api_key: str
    project_id: int

    @classmethod
    def from_env(cls):
        load_dotenv()

        api_url = os.getenv("FLAGSMITH_API_URL")
        api_key = os.getenv("FLAGSMITH_API_KEY")
        project_id = os.getenv("FLAGSMITH_PROJECT_ID", "1")

        if not api_url:
            raise ValueError("FLAGSMITH_API_URL is missing")

        if not api_key:
            raise ValueError("FLAGSMITH_API_KEY is missing")

        try:
            project_id = int(project_id)
        except ValueError as exc:
            raise ValueError("FLAGSMITH_PROJECT_ID must be an integer") from exc

        if project_id <= 0:
            raise ValueError("FLAGSMITH_PROJECT_ID must be positive")

        return cls(api_url.rstrip("/"), api_key, project_id)

    def get_client(self) -> FlagsmithClient:
        return FlagsmithClient(self.api_url, self.api_key)