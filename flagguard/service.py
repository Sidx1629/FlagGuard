
from .client import FlagsmithClient
from .exceptions import APIError, ResourceNotFoundError


class FlagGuardService:
    def __init__(
        self,
        client: FlagsmithClient,
        project_id: int | None = None,
        organisation_id: int | None = None,
    ) -> None:
        self.client = client
        self.project_id = project_id
        self.organisation_id = organisation_id

    def _require_project_id(self) -> int:
        if self.project_id is None:
            if self.organisation_id is None:
                raise ValueError(
                    "No active organisation or project configured. "
                    "Run 'flagguard organisation switch' and 'flagguard project switch'."
                )
            raise ValueError(
                "No active project configured. "
                "Run 'flagguard project switch' to select a project."
            )
        return self.project_id

    def _require_organisation_id(self, organisation_id: int | None = None) -> int:
        org_id = (
            organisation_id if organisation_id is not None else self.organisation_id
        )
        if org_id is None:
            raise ValueError(
                "No active organisation configured. "
                "Run 'flagguard organisation switch' to select an organisation."
            )
        return org_id

    def list_organisations(self) -> list[dict]:
        orgs = self.client.get_organisations()
        for org in orgs:
            if not self._is_valid_int(org.get("id")) or not isinstance(
                org.get("name"), str
            ):
                raise APIError("Unexpected organisation response format")
        return orgs

    def list_projects(self, organisation_id: int | None = None) -> list[dict]:
        org_id = self._require_organisation_id(organisation_id)
        projects = self.client.get_projects(org_id)
        for project in projects:
            if not self._is_valid_int(project.get("id")) or not isinstance(
                project.get("name"), str
            ):
                raise APIError("Unexpected project response format")
        return projects

    def validate_organisation(self, organisation_id: int) -> dict:
        for org in self.list_organisations():
            if org["id"] == organisation_id:
                return org
        raise ResourceNotFoundError(
            f"Active organisation (ID: {organisation_id}) not found or inaccessible. "
            "Run 'flagguard organisation switch' to select a valid organisation."
        )

    def validate_project(
        self,
        project_id: int,
        organisation_id: int | None = None,
    ) -> dict:
        org_id = self._require_organisation_id(organisation_id)
        for project in self.list_projects(org_id):
            if project["id"] == project_id:
                return project
        raise ResourceNotFoundError(
            f"Active project (ID: {project_id}) not found in organisation "
            f"(ID: {org_id}). Run 'flagguard project switch' to select a valid project."
        )

    def get_status(self) -> dict:
        connected = self.client.health_check()
        if not connected:
            return {"connected": False}

        result: dict[str, object] = {"connected": True}
        if self.organisation_id is not None:
            result["organisation"] = self.validate_organisation(
                self.organisation_id
            )
        if self.project_id is not None:
            if self.organisation_id is not None:
                result["project"] = self.validate_project(
                    self.project_id, self.organisation_id
                )
            else:
                self.list_environments()
                result["project"] = {"id": self.project_id}
        return result

    def list_environments(self) -> list[dict]:
        return self.client.get_environments(self._require_project_id())

    def list_flags(self) -> list[dict]:
        return self.client.get_features(self._require_project_id())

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
