import unittest.mock

import pytest
import requests

import flagguard.client
import flagguard.exceptions


@pytest.fixture
def client():
    return flagguard.client.FlagsmithClient(
        base_url="http://localhost:8000",
        api_key="test-api-key",
    )


def mock_response(status_code=200, json_data=None):
    response = unittest.mock.Mock()
    response.status_code = status_code
    response.json.return_value = json_data if json_data is not None else {}
    response.raise_for_status.return_value = None
    return response


# -------------------------
# Client initialization
# -------------------------


def test_client_initialization(client):
    assert client.base_url == "http://localhost:8000"
    assert client.timeout == 10
    assert client.session.headers["Authorization"] == "Api-Key test-api-key"


# -------------------------
# API resource methods
# -------------------------


def test_get_organisations(client):
    expected = [{"id": 1, "name": "FlagGuard"}]
    client.session.request = unittest.mock.Mock(
        return_value=mock_response(json_data=expected)
    )

    result = client.get_organisations()

    assert result == expected
    client.session.request.assert_called_once()

    call = client.session.request.call_args
    assert call.kwargs["method"] == "GET"
    assert call.kwargs["url"] == "http://localhost:8000/api/v1/organisations/"


def test_get_projects(client):
    expected = [{"id": 10, "name": "FlagGuard Demo"}]
    client.session.request = unittest.mock.Mock(
        return_value=mock_response(json_data=expected)
    )

    result = client.get_projects(organisation_id=1)

    assert result == expected

    call = client.session.request.call_args
    assert call.kwargs["method"] == "GET"
    assert call.kwargs["url"] == "http://localhost:8000/api/v1/projects/"
    assert call.kwargs["params"] == {"organisation": 1}


def test_get_environments(client):
    expected = [{"id": 20, "name": "Development"}]
    client.session.request = unittest.mock.Mock(
        return_value=mock_response(json_data=expected)
    )

    result = client.get_environments(project_id=10)

    assert result == expected

    call = client.session.request.call_args
    assert call.kwargs["method"] == "GET"
    assert call.kwargs["url"] == "http://localhost:8000/api/v1/environments/"
    assert call.kwargs["params"] == {"project": 10}


def test_get_features(client):
    expected = [{"id": 30, "name": "new_checkout"}]
    client.session.request = unittest.mock.Mock(
        return_value=mock_response(json_data=expected)
    )

    result = client.get_features(project_id=10)

    assert result == expected

    call = client.session.request.call_args
    assert call.kwargs["method"] == "GET"


# -------------------------
# Health check
# -------------------------


def test_health_check_success(client):
    client.session.get = unittest.mock.Mock(return_value=unittest.mock.Mock(ok=True))

    assert client.health_check() is True


def test_health_check_failure(client):
    client.session.get = unittest.mock.Mock(side_effect=requests.ConnectionError)

    assert client.health_check() is False


# -------------------------
# HTTP error handling
# -------------------------


@pytest.mark.parametrize(
    ("status_code", "expected_exception"),
    [
        (401, flagguard.exceptions.AuthenticationError),
        (403, flagguard.exceptions.PermissionDeniedError),
        (404, flagguard.exceptions.ResourceNotFoundError),
        (429, flagguard.exceptions.APIError),
        (500, flagguard.exceptions.APIError),
        (503, flagguard.exceptions.APIError),
    ],
)
def test_http_errors(client, status_code, expected_exception):
    client.session.request = unittest.mock.Mock(
        return_value=mock_response(status_code=status_code)
    )

    with pytest.raises(expected_exception):
        client._request("GET", "/api/v1/organisations/")


def test_request_timeout(client):
    client.session.request = unittest.mock.Mock(side_effect=requests.Timeout)

    with pytest.raises(flagguard.exceptions.FlagGuardConnectionError):
        client._request("GET", "/api/v1/organisations/")


def test_connection_error(client):
    client.session.request = unittest.mock.Mock(side_effect=requests.ConnectionError)

    with pytest.raises(flagguard.exceptions.FlagGuardConnectionError):
        client._request("GET", "/api/v1/organisations/")


# -------------------------
# Response handling
# -------------------------


def test_empty_response(client):
    response = mock_response(status_code=204)
    client.session.request = unittest.mock.Mock(return_value=response)

    result = client._request("DELETE", "/api/v1/test/")

    assert result is None


def test_json_response(client):
    expected = {"id": 1, "name": "FlagGuard"}
    client.session.request = unittest.mock.Mock(
        return_value=mock_response(json_data=expected)
    )

    result = client._request("GET", "/api/v1/test/")

    assert result == expected


def test_get_environment_feature_states(client, mocker):
    mock_response = {
        "count": 1,
        "next": None,
        "previous": None,
        "results": [
            {
                "id": 12,
                "feature": 1,
                "enabled": True,
            }
        ],
    }

    request_mock = mocker.patch.object(
        client,
        "_request",
        return_value=mock_response,
    )

    result = client.get_environment_feature_states("dev-key")

    assert result == mock_response["results"]
    request_mock.assert_called_once_with(
        method="GET",
        endpoint="/api/v1/environments/dev-key/featurestates/",
    )


def test_get_environment_feature_states_empty(client, mocker):
    mocker.patch.object(
        client,
        "_request",
        return_value={
            "count": 0,
            "next": None,
            "previous": None,
            "results": [],
        },
    )

    result = client.get_environment_feature_states("dev-key")

    assert result == []


def test_get_environment_feature_state(client, mocker):
    mock_response = {
        "id": 12,
        "feature": 1,
        "enabled": False,
    }

    request_mock = mocker.patch.object(
        client,
        "_request",
        return_value=mock_response,
    )

    result = client.get_environment_feature_state(
        "dev-key",
        12,
    )

    assert result == mock_response
    request_mock.assert_called_once_with(
        method="GET",
        endpoint="/api/v1/environments/dev-key/featurestates/12/",
    )


def test_update_environment_feature_state(client, mocker):
    mock_response = {
        "id": 12,
        "feature": 1,
        "enabled": True,
    }

    request_mock = mocker.patch.object(
        client,
        "_request",
        return_value=mock_response,
    )

    result = client.update_environment_feature_state(
        "dev-key",
        12,
        True,
    )

    assert result["enabled"] is True

    request_mock.assert_called_once_with(
        method="PATCH",
        endpoint="/api/v1/environments/dev-key/featurestates/12/",
        json={"enabled": True},
    )


def test_update_environment_feature_state_sends_false(client, mocker):
    mock_response = {
        "id": 12,
        "feature": 1,
        "enabled": False,
    }

    request_mock = mocker.patch.object(
        client,
        "_request",
        return_value=mock_response,
    )

    result = client.update_environment_feature_state(
        "dev-key",
        12,
        False,
    )

    assert result["enabled"] is False

    request_mock.assert_called_once_with(
        method="PATCH",
        endpoint="/api/v1/environments/dev-key/featurestates/12/",
        json={"enabled": False},
    )


# -------------------------
# Hardening & Pagination
# -------------------------


def test_generic_api_error_does_not_expose_response_body(client):
    response = mock_response(status_code=400)
    response.text = "sensitive-internal-traceback-or-token"
    response.raise_for_status.side_effect = requests.HTTPError("400 Bad Request")
    client.session.request = unittest.mock.Mock(return_value=response)

    with pytest.raises(flagguard.exceptions.APIError) as exc_info:
        client._request("GET", "/api/v1/organisations/")

    assert "400" in str(exc_info.value)
    assert "sensitive-internal-traceback-or-token" not in str(exc_info.value)


def test_unexpected_requests_exception_raises_connection_error(client):
    client.session.request = unittest.mock.Mock(
        side_effect=requests.exceptions.SSLError("secret-url-detail")
    )

    with pytest.raises(flagguard.exceptions.FlagGuardConnectionError) as exc_info:
        client._request("GET", "/api/v1/organisations/")

    assert "secret-url-detail" not in str(exc_info.value)


def test_invalid_json_raises_api_error(client):
    response = mock_response(status_code=200)
    response.json.side_effect = requests.exceptions.JSONDecodeError("msg", "doc", 0)
    client.session.request = unittest.mock.Mock(return_value=response)

    with pytest.raises(flagguard.exceptions.APIError, match="invalid JSON"):
        client._request("GET", "/api/v1/organisations/")


def test_non_dict_collection_items_rejected(client):
    client.session.request = unittest.mock.Mock(
        return_value=mock_response(json_data={"results": ["not-a-dict"], "next": None})
    )

    with pytest.raises(flagguard.exceptions.APIError, match="Unexpected API response"):
        client.get_features(project_id=1)


def test_malformed_update_response_rejected(client):
    client.session.request = unittest.mock.Mock(
        return_value=mock_response(status_code=204)
    )

    with pytest.raises(flagguard.exceptions.APIError, match="Unexpected API response"):
        client.update_environment_feature_state("dev-key", 12, True)


def test_pagination_single_page(client):
    client.session.request = unittest.mock.Mock(
        return_value=mock_response(
            json_data={"count": 1, "next": None, "results": [{"id": 1, "name": "f1"}]}
        )
    )

    result = client.get_features(1)

    assert result == [{"id": 1, "name": "f1"}]
    assert client.session.request.call_count == 1


def test_pagination_multiple_pages_absolute_same_origin(client):
    page1 = mock_response(
        json_data={
            "count": 2,
            "next": "http://localhost:8000/api/v1/projects/1/features/?page=2",
            "results": [{"id": 1, "name": "f1"}],
        }
    )
    page2 = mock_response(
        json_data={
            "count": 2,
            "next": None,
            "results": [{"id": 2, "name": "f2"}],
        }
    )
    client.session.request = unittest.mock.Mock(side_effect=[page1, page2])

    result = client.get_features(1)

    assert result == [{"id": 1, "name": "f1"}, {"id": 2, "name": "f2"}]
    assert client.session.request.call_count == 2


def test_pagination_relative_next_link(client):
    page1 = mock_response(
        json_data={
            "count": 2,
            "next": "/api/v1/projects/1/features/?page=2",
            "results": [{"id": 1, "name": "f1"}],
        }
    )
    page2 = mock_response(
        json_data={
            "count": 2,
            "next": None,
            "results": [{"id": 2, "name": "f2"}],
        }
    )
    client.session.request = unittest.mock.Mock(side_effect=[page1, page2])

    result = client.get_features(1)

    assert len(result) == 2
    assert (
        client.session.request.call_args_list[1].kwargs["url"]
        == "http://localhost:8000/api/v1/projects/1/features/?page=2"
    )


def test_pagination_empty_final_page(client):
    page1 = mock_response(
        json_data={
            "count": 1,
            "next": "/api/v1/projects/1/features/?page=2",
            "results": [{"id": 1, "name": "f1"}],
        }
    )
    page2 = mock_response(
        json_data={"count": 1, "next": None, "results": []}
    )
    client.session.request = unittest.mock.Mock(side_effect=[page1, page2])

    result = client.get_features(1)

    assert result == [{"id": 1, "name": "f1"}]


def test_pagination_rejects_cross_origin_without_sending_credentials(client):
    page1 = mock_response(
        json_data={
            "count": 2,
            "next": "https://evil.example.com/steal-key",
            "results": [{"id": 1, "name": "f1"}],
        }
    )
    client.session.request = unittest.mock.Mock(return_value=page1)

    with pytest.raises(flagguard.exceptions.APIError, match="cross-origin"):
        client.get_features(1)

    assert client.session.request.call_count == 1


def test_pagination_rejects_repeated_url_loop(client):
    loop_url = "http://localhost:8000/api/v1/projects/1/features/?page=2"
    page1 = mock_response(
        json_data={"next": loop_url, "results": [{"id": 1, "name": "f1"}]}
    )
    page2 = mock_response(
        json_data={"next": loop_url, "results": [{"id": 2, "name": "f2"}]}
    )
    client.session.request = unittest.mock.Mock(side_effect=[page1, page2])

    with pytest.raises(flagguard.exceptions.APIError, match="loop"):
        client.get_features(1)


def test_pagination_failure_propagates_error(client):
    page1 = mock_response(
        json_data={
            "next": "/api/v1/projects/1/features/?page=2",
            "results": [{"id": 1, "name": "f1"}],
        }
    )
    client.session.request = unittest.mock.Mock(
        side_effect=[page1, requests.Timeout("timed out")]
    )

    with pytest.raises(flagguard.exceptions.FlagGuardConnectionError):
        client.get_features(1)
