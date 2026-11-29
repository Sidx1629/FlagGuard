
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
            if isinstance(item.get("name"), str)
            and item["name"].casefold() == name.casefold()
        ]

        if not matches:
            raise ResourceNotFoundError(f"{resource} '{name}' not found")

        if len(matches) > 1:
            raise APIError(f"Multiple {resource} entries found for '{name}'")

        return matches[0]

    @staticmethod
    def _is_valid_int(value: object) -> bool:
        return isinstance(value, int) and not isinstance(value, bool)

    def _get_environment(self, environment_name: str) -> dict:
        environment = self._find_unique(
            self.list_environments(),
            environment_name,
            "Environment",
        )

        if not self._is_valid_int(environment.get("id")) or not isinstance(
            environment.get("name"), str
        ):
            raise APIError("Unexpected environment response format")

        api_key = environment.get("api_key")
        if not isinstance(api_key, str) or not api_key.strip():
            raise APIError("Environment API key is missing")

        return environment

    def _get_feature(self, feature_name: str) -> dict:
        feature = self._find_unique(
            self.list_flags(),
            feature_name,
            "Feature",
        )

        if not self._is_valid_int(feature.get("id")) or not isinstance(
            feature.get("name"), str
        ):
            raise APIError("Unexpected feature response format")

        return feature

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

        state = matches[0]
        if not self._is_valid_int(state.get("id")) or not isinstance(
            state.get("enabled"), bool
        ):
            raise APIError("Unexpected feature state response format")

        return state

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
        expected_current_state: bool | None = None,
    ) -> dict:
        if not isinstance(enabled, bool):
            raise ValueError("'enabled' must be a boolean")

        if expected_current_state is not None and not isinstance(
            expected_current_state, bool
        ):
            raise ValueError("'expected_current_state' must be a boolean")

        environment = self._get_environment(environment_name)
        feature = self._get_feature(feature_name)

        current_state = self._get_environment_state(environment, feature)

        if (
            expected_current_state is not None
            and current_state["enabled"] is not expected_current_state
        ):
            raise APIError(
                f"Flag state changed remotely for '{feature['name']}' "
                f"in '{environment['name']}' "
                f"(expected {expected_current_state}, "
                f"found {current_state['enabled']})"
            )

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

        if (
            not isinstance(updated_state, dict)
            or updated_state.get("enabled") is not enabled
        ):
            raise APIError("Flag update could not be verified")

        return {
            "environment": environment["name"],
            "feature": feature["name"],
            "enabled": enabled,
            "changed": True,
            "verified": True,
        }
