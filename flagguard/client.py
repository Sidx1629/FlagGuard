from urllib.parse import urljoin, urlparse

import requests
from .exceptions import (
    APIError,
    AuthenticationError,
    FlagGuardConnectionError,
    PermissionDeniedError,
    ResourceNotFoundError,
)


class FlagsmithClient:
    def __init__(self, base_url: str, api_key: str, timeout: int = 10) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Api-Key {api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        })

    @staticmethod
    def _origin(parsed) -> tuple[str, str, int | None]:
        port = parsed.port
        if port is None:
            if parsed.scheme == "http":
                port = 80
            elif parsed.scheme == "https":
                port = 443
        return (
            parsed.scheme.casefold(),
            (parsed.hostname or "").casefold(),
            port,
        )

    def _validate_next_url(self, next_url: str) -> str:
        candidate = next_url.strip()
        if not candidate:
            raise APIError("Invalid pagination URL")

        resolved = urljoin(self.base_url + "/", candidate)
        base_parsed = urlparse(self.base_url)
        target_parsed = urlparse(resolved)

        if (
            target_parsed.scheme not in {"http", "https"}
            or not target_parsed.hostname
            or self._origin(target_parsed) != self._origin(base_parsed)
        ):
            raise APIError("Refusing to follow cross-origin pagination URL")

        return resolved

    def _request(
        self,
        method: str,
        endpoint: str,
        params: dict | None = None,
        json: dict | None = None,
    ) -> dict | list | None:
        if endpoint.startswith(("http://", "https://")):
            clean_endpoint = self._validate_next_url(endpoint)
        else:
            clean_endpoint = self.base_url + "/" + endpoint.lstrip("/")
        try:
            response = self.session.request(
                method=method,
                url=clean_endpoint,
                params=params,
                json=json,
                timeout=self.timeout,
            )
        except requests.Timeout as exc:
            raise FlagGuardConnectionError("Request timed out") from exc
        except requests.ConnectionError as exc:
            raise FlagGuardConnectionError("Unable to connect to FlagSmith") from exc
        except requests.RequestException as exc:
            raise FlagGuardConnectionError("Flagsmith request failed") from exc

        if response.status_code == 401:
            raise AuthenticationError("Invalid API credentials")

        if response.status_code == 403:
            raise PermissionDeniedError("Insufficient permissions")

        if response.status_code == 404:
            raise ResourceNotFoundError("Requested resource not found")

        if response.status_code == 429:
            raise APIError("Rate limit exceeded")

        if response.status_code >= 500:
            raise APIError("Flagsmith server error")

        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            raise APIError(
                f"Flagsmith API request failed with status {response.status_code}"
            ) from exc
        if response.status_code == 204:
            return None

        try:
            return response.json()
        except requests.exceptions.JSONDecodeError as exc:
            raise APIError("Flagsmith returned invalid JSON") from exc

    def _extract_results(self, response: dict | list | None) -> list[dict]:
        if response is None:
            return []

        if isinstance(response, list):
            if not all(isinstance(item, dict) for item in response):
                raise APIError("Unexpected API response format")
            return response

        if isinstance(response, dict):
            results = response.get("results")
            if isinstance(results, list):
                if not all(isinstance(item, dict) for item in results):
                    raise APIError("Unexpected API response format")
                return results

        raise APIError("Unexpected API response format")

    def _request_paginated(
        self,
        endpoint: str,
        params: dict | None = None,
        max_pages: int = 100,
    ) -> list[dict]:
        if params is None:
            response = self._request(method="GET", endpoint=endpoint)
        else:
            response = self._request(method="GET", endpoint=endpoint, params=params)

        all_results = list(self._extract_results(response))
        if not isinstance(response, dict):
            return all_results

        seen_urls: set[str] = set()
        next_url = response.get("next")

        while next_url is not None:
            if not isinstance(next_url, str):
                raise APIError("Invalid pagination URL")

            validated_url = self._validate_next_url(next_url)
            if validated_url in seen_urls:
                raise APIError("Pagination loop detected")

            if len(seen_urls) + 1 >= max_pages:
                raise APIError("Pagination page limit exceeded")

            seen_urls.add(validated_url)
            page = self._request(method="GET", endpoint=validated_url)
            if not isinstance(page, dict):
                raise APIError("Unexpected API response format")

            all_results.extend(self._extract_results(page))
            next_url = page.get("next")

        return all_results

    def get_organisations(self) -> list[dict]:
        return self._request_paginated(endpoint="/api/v1/organisations/")

    def get_projects(self, organisation_id: int) -> list[dict]:
        return self._request_paginated(
            endpoint="/api/v1/projects/",
            params={"organisation": organisation_id},
        )

    def get_environments(self, project_id: int) -> list[dict]:
        return self._request_paginated(
            endpoint="/api/v1/environments/",
            params={"project": project_id},
        )

    def get_features(self, project_id: int) -> list[dict]:
        return self._request_paginated(
            endpoint=f"/api/v1/projects/{project_id}/features/",
        )

    def get_environment_feature_states(
        self,
        environment_api_key: str,
    ) -> list[dict]:
        return self._request_paginated(
            endpoint=f"/api/v1/environments/{environment_api_key}/featurestates/"
        )

    def get_environment_feature_state(
        self,
        environment_api_key: str,
        feature_state_id: int,
    ) -> dict:
        response = self._request(
            method="GET",
            endpoint=(
                f"/api/v1/environments/{environment_api_key}"
                f"/featurestates/{feature_state_id}/"
            ),
        )
        if not isinstance(response, dict):
            raise APIError("Unexpected API response format")
        return response

    def update_environment_feature_state(
        self,
        environment_api_key: str,
        feature_state_id: int,
        enabled: bool,
    ) -> dict:
        response = self._request(
            method="PATCH",
            endpoint=(
                f"/api/v1/environments/{environment_api_key}"
                f"/featurestates/{feature_state_id}/"
            ),
            json={"enabled": enabled},
        )
        if not isinstance(response, dict):
            raise APIError("Unexpected API response format")
        return response
        

    def health_check(self)->bool:
        try:
            response = self.session.get(
                f"{self.base_url}/health/liveness/",
                timeout=self.timeout
            )
            return response.ok
        except requests.RequestException:
            return False
    