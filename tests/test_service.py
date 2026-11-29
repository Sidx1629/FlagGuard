import pytest
from unittest.mock import Mock

from flagguard.service import FlagGuardService
from flagguard.exceptions import APIError, ResourceNotFoundError


@pytest.fixture
def client():
    return Mock()


@pytest.fixture
def service(client):
    return FlagGuardService(client=client, project_id=1)


@pytest.fixture
def environment():
    return {
        "id": 1,
        "name": "Development",
        "api_key": "test-environment-key",
    }


@pytest.fixture
def feature():
    return {
        "id": 2,
        "name": "dark_mode",
    }


@pytest.fixture
def feature_state():
    return {
        "id": 3,
        "feature": 2,
        "enabled": False,
        "identity": None,
        "environment": 1,
        "feature_segment": None,
    }


def setup_service(service, client, environment, feature, feature_state):
    client.get_environments.return_value = [environment]
    client.get_features.return_value = [feature]
    client.get_environment_feature_states.return_value = [feature_state]


def test_list_environments(service, client, environment):
    client.get_environments.return_value = [environment]

    assert service.list_environments() == [environment]
    client.get_environments.assert_called_once_with(1)


def test_list_flags(service, client, feature):
    client.get_features.return_value = [feature]

    assert service.list_flags() == [feature]
    client.get_features.assert_called_once_with(1)


def test_get_flag(service, client, environment, feature, feature_state):
    setup_service(service, client, environment, feature, feature_state)

    result = service.get_flag("Development", "dark_mode")

    assert result["enabled"] is False
    assert result["feature_state_id"] == 3
    assert result["feature"] == "dark_mode"


def test_get_flag_case_insensitive(
    service, client, environment, feature, feature_state
):
    setup_service(service, client, environment, feature, feature_state)

    result = service.get_flag("development", "DARK_MODE")

    assert result["enabled"] is False


def test_get_flag_missing_feature(service, client, environment):
    client.get_environments.return_value = [environment]
    client.get_features.return_value = []

    with pytest.raises(ResourceNotFoundError):
        service.get_flag("Development", "dark_mode")


def test_get_flag_missing_environment(service, client, feature):
    client.get_environments.return_value = []
    client.get_features.return_value = [feature]

    with pytest.raises(ResourceNotFoundError):
        service.get_flag("Development", "dark_mode")


def test_get_flag_missing_state(
    service, client, environment, feature
):
    client.get_environments.return_value = [environment]
    client.get_features.return_value = [feature]
    client.get_environment_feature_states.return_value = []

    with pytest.raises(ResourceNotFoundError):
        service.get_flag("Development", "dark_mode")


def test_set_flag_state_enables(
    service, client, environment, feature, feature_state
):
    setup_service(service, client, environment, feature, feature_state)

    updated_state = {**feature_state, "enabled": True}
    client.get_environment_feature_state.return_value = updated_state

    result = service.set_flag_state("Development", "dark_mode", True)

    client.update_environment_feature_state.assert_called_once_with(
        environment_api_key="test-environment-key",
        feature_state_id=3,
        enabled=True,
    )
    assert result["enabled"] is True
    assert result["changed"] is True
    assert result["verified"] is True


def test_set_flag_state_disables(
    service, client, environment, feature, feature_state
):
    enabled_state = {**feature_state, "enabled": True}
    setup_service(service, client, environment, feature, enabled_state)

    client.get_environment_feature_state.return_value = feature_state

    result = service.set_flag_state("Development", "dark_mode", False)

    assert result["enabled"] is False
    assert result["changed"] is True
    client.update_environment_feature_state.assert_called_once()


def test_set_flag_state_already_enabled(
    service, client, environment, feature, feature_state
):
    enabled_state = {**feature_state, "enabled": True}
    setup_service(service, client, environment, feature, enabled_state)

    result = service.set_flag_state("Development", "dark_mode", True)

    assert result["changed"] is False
    assert result["verified"] is True
    client.update_environment_feature_state.assert_not_called()


def test_set_flag_state_verification_failure(
    service, client, environment, feature, feature_state
):
    setup_service(service, client, environment, feature, feature_state)

    client.get_environment_feature_state.return_value = feature_state

    with pytest.raises(APIError):
        service.set_flag_state("Development", "dark_mode", True)


def test_set_flag_state_rejects_non_boolean(
    service, client
):
    with pytest.raises(ValueError):
        service.set_flag_state("Development", "dark_mode", "true")


def test_set_flag_state_aborts_on_expected_current_state_mismatch(
    service, client, environment, feature, feature_state
):
    enabled_state = {**feature_state, "enabled": True}
    setup_service(service, client, environment, feature, enabled_state)

    with pytest.raises(APIError, match="changed remotely"):
        service.set_flag_state(
            "Development",
            "dark_mode",
            True,
            expected_current_state=False,
        )

    client.update_environment_feature_state.assert_not_called()


def test_get_flag_rejects_non_string_name_in_api_response(
    service, client, environment
):
    client.get_environments.return_value = [environment]
    client.get_features.return_value = [{"id": 2, "name": None}]

    with pytest.raises(ResourceNotFoundError):
        service.get_flag("Development", "dark_mode")


def test_get_flag_rejects_missing_required_fields(
    service, client, environment, feature
):
    client.get_environments.return_value = [environment]
    client.get_features.return_value = [feature]
    client.get_environment_feature_states.return_value = [
        {"id": 3, "feature": 2, "identity": None, "environment": 1, "feature_segment": None}
    ]

    with pytest.raises(APIError, match="Unexpected feature state"):
        service.get_flag("Development", "dark_mode")


def test_set_flag_state_rejects_malformed_verification_response(
    service, client, environment, feature, feature_state
):
    setup_service(service, client, environment, feature, feature_state)
    client.get_environment_feature_state.return_value = None

    with pytest.raises(APIError, match="could not be verified"):
        service.set_flag_state("Development", "dark_mode", True)


def test_list_organisations(service, client):
    client.get_organisations.return_value = [{"id": 1, "name": "Sid"}]

    assert service.list_organisations() == [{"id": 1, "name": "Sid"}]


def test_list_organisations_rejects_malformed(service, client):
    client.get_organisations.return_value = [{"id": "bad", "name": "Sid"}]

    with pytest.raises(APIError, match="Unexpected organisation"):
        service.list_organisations()


def test_list_projects_requires_organisation_id(client):
    svc = FlagGuardService(client=client, project_id=None, organisation_id=None)

    with pytest.raises(ValueError, match="No active organisation configured"):
        svc.list_projects()


def test_validate_project_rejects_project_from_another_organisation(client):
    svc = FlagGuardService(client=client, project_id=99, organisation_id=1)
    client.get_projects.return_value = [{"id": 1, "name": "ecommerce"}]

    with pytest.raises(ResourceNotFoundError, match="not found in organisation"):
        svc.validate_project(99)


def test_list_environments_and_flags_require_project_id(client):
    svc = FlagGuardService(client=client, project_id=None, organisation_id=1)

    with pytest.raises(ValueError, match="No active project configured"):
        svc.list_environments()

    with pytest.raises(ValueError, match="No active project configured"):
        svc.list_flags()


def test_get_status_validates_active_organisation_and_project(client):
    svc = FlagGuardService(client=client, project_id=2, organisation_id=1)
    client.health_check.return_value = True
    client.get_organisations.return_value = [{"id": 1, "name": "Sid"}]
    client.get_projects.return_value = [{"id": 2, "name": "payments"}]

    status = svc.get_status()

    assert status["connected"] is True
    assert status["organisation"] == {"id": 1, "name": "Sid"}
    assert status["project"] == {"id": 2, "name": "payments"}


def test_get_status_raises_on_deleted_organisation(client):
    svc = FlagGuardService(client=client, project_id=2, organisation_id=999)
    client.health_check.return_value = True
    client.get_organisations.return_value = [{"id": 1, "name": "Sid"}]

    with pytest.raises(ResourceNotFoundError, match="Active organisation"):
        svc.get_status()