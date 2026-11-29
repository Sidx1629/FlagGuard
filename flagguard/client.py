import requests
from .exceptions import FlagGuardConnectionError,AuthenticationError,PermissionDeniedError, ResourceNotFoundError,APIError
class FlagsmithClient:
    def __init__(self,base_url:str, api_key:str,timeout:int = 10)->None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session  = requests.Session()
        self.session.headers.update({
            "Authorization": f"Api-Key {api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        })

    def _request(self,method:str, endpoint:str,params:dict|None = None, json:dict|None = None)->dict|list|None:
        clean_endpoint = self.base_url + "/" + endpoint.lstrip("/")
        try:
            response = self.session.request(method=method,url=clean_endpoint,params=params,json=json,timeout=self.timeout)
        except requests.Timeout as exc:
            raise FlagGuardConnectionError("Request timed out") from exc
        except requests.ConnectionError as exc:
            raise FlagGuardConnectionError("Unable to connect to FlagSmith") from exc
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
                f"Flagsmith API request failed: "
                f"{response.status_code} - {response.text}"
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
            return response

        if isinstance(response, dict):
            results = response.get("results")
            if isinstance(results, list):
                return results

        raise APIError("Unexpected API response format")

    def get_organisations(self) -> list[dict]:
        response = self._request(method="GET", endpoint="/api/v1/organisations/")
        return self._extract_results(response)

    def get_projects(self, organisation_id: int) -> list[dict]:
        response = self._request(
            method="GET",
            endpoint="/api/v1/projects/",
            params={"organisation": organisation_id},
        )
        return self._extract_results(response)

    def get_environments(self, project_id: int) -> list[dict]:
        response = self._request(
            method="GET",
            endpoint="/api/v1/environments/",
            params={"project": project_id},
        )
        return self._extract_results(response)

    def get_features(self, project_id: int) -> list[dict]:
        response = self._request(
            method="GET",
            endpoint=f"/api/v1/projects/{project_id}/features/",
        )
        return self._extract_results(response)

    def get_environment_feature_states(
            self,
            environment_api_key:str
    )->list[dict]:
        response = self._request(
            method="GET",
            endpoint=f"/api/v1/environments/{environment_api_key}/featurestates/"
        )
        return self._extract_results(response=response)

    def get_environment_feature_state(
    self,
    environment_api_key: str,
    feature_state_id: int,
) -> dict:
        return self._request(
            method="GET",
            endpoint=(
                 f"/api/v1/environments/{environment_api_key}"
                 f"/featurestates/{feature_state_id}/"
            )
        )

    def update_environment_feature_state(
        self,
        environment_api_key: str,
        feature_state_id: int,
        enabled: bool,
    ) -> dict:
        return self._request(
        method="PATCH",
        endpoint=(
            f"/api/v1/environments/{environment_api_key}"
            f"/featurestates/{feature_state_id}/"
        ),
        json={"enabled": enabled},
        )
        

    def health_check(self)->bool:
        try:
            response = self.session.get(
                f"{self.base_url}/health/liveness/",
                timeout=self.timeout
            )
            return response.ok
        except requests.RequestException:
            return False
    