
from .client import FlagsmithClient
from .exceptions import APIError, ResourceNotFoundError


class FlagGuardService:
    def __init__(self, client: FlagsmithClient, project_id: int) -> None:
        self.client = client
        self.project_id = project_id

    def get_status(self) -> dict:
        return {"connected": self.client.health_check()}

    def list_environments(self) -> list[dict]:
        return self.client.get_environments(self.project_id)

    def list_flags(self) -> list[dict]:
        return self.client.get_features(self.project_id)

    def _find_unique(self, items: list[dict], name: str, resource: str) -> dict:
        matches = [
            item for item in items
            if item.get("name", "").casefold() == name.casefold()
        ]

        if not matches:
            raise ResourceNotFoundError(f"{resource} '{name}' not found")

        if len(matches) > 1:
            raise APIError(f"Multiple {resource} entries found for '{name}'")

        return matches[0]

    def _get_environment(self, environment_name: str) -> dict:
        environment = self._find_unique(
            self.list_environments(),
            environment_name,
            "Environment",
        )

        if not environment.get("api_key"):
            raise APIError("Environment API key is missing")

        return environment

    def _get_feature(self, feature_name: str) -> dict:
        return self._find_unique(
            self.list_flags(),
            feature_name,
            "Feature",
        )

    def _get_environment_state(
        self,
        environment: dict,
        feature: dict,
    ) -> dict:
        states = self.client.get_environment_feature_states(
            environment_api_key=environment["api_key"]
        )

        matches = [
            state for state in states
            if state.get("feature") == feature["id"]
            and state.get("identity") is None
            and state.get("environment") == environment["id"]
            and state.get("feature_segment") is None
        ]

        if not matches:
            raise ResourceNotFoundError(
                f"No environment-level state found for '{feature['name']}' "
                f"in '{environment['name']}'"
            )

        if len(matches) > 1:
            raise APIError(
                f"Multiple environment-level states found for "
                f"'{feature['name']}'"
            )

        return matches[0]

    def get_flag(self, environment_name: str, feature_name: str) -> dict:
        environment = self._get_environment(environment_name)
        feature = self._get_feature(feature_name)
        state = self._get_environment_state(environment, feature)

        return {
            "environment": environment["name"],
            "feature": feature["name"],
            "enabled": state["enabled"],
            "feature_state_id": state["id"],
        }

    def set_flag_state(
        self,
        environment_name: str,
        feature_name: str,
        enabled: bool,
    ) -> dict:
        if not isinstance(enabled, bool):
            raise ValueError("'enabled' must be a boolean")

        environment = self._get_environment(environment_name)
        feature = self._get_feature(feature_name)

        current_state = self._get_environment_state(environment, feature)

        if current_state["enabled"] == enabled:
            return {
                "environment": environment["name"],
                "feature": feature["name"],
                "enabled": enabled,
                "changed": False,
                "verified": True,
            }

        self.client.update_environment_feature_state(
            environment_api_key=environment["api_key"],
            feature_state_id=current_state["id"],
            enabled=enabled,
        )

        updated_state = self.client.get_environment_feature_state(
            environment_api_key=environment["api_key"],
            feature_state_id=current_state["id"],
        )

        if updated_state.get("enabled") is not enabled:
            raise APIError("Flag update could not be verified")

        return {
            "environment": environment["name"],
            "feature": feature["name"],
            "enabled": enabled,
            "changed": True,
            "verified": True,
        }
