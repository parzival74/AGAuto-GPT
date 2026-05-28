"""Octopus Energy REST API client.

Octopus Energy exposes a REST API authenticated via HTTP Basic Auth, where the
account holder's API key is used as the username and the password is empty.
There is no browser-style "login": a request is considered authenticated when
it carries valid Basic credentials. The :func:`login` helper below performs an
authenticated request against the account endpoint to verify the API key.

API key reference: https://developer.octopus.energy/rest/guides/api-basics
"""
from __future__ import annotations

from typing import Any, Optional

import requests
from requests.auth import HTTPBasicAuth

from autogpt.config import Config

OCTOPUS_API_BASE_URL = "https://api.octopus.energy/v1"
DEFAULT_TIMEOUT = 30


class OctopusEnergyError(Exception):
    """Raised when the Octopus Energy API returns an error or is misconfigured."""


class OctopusEnergyClient:
    """Thin client around the Octopus Energy REST API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        account_number: Optional[str] = None,
        base_url: str = OCTOPUS_API_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        cfg = Config()
        self.api_key = api_key or cfg.octopus_api_key
        self.account_number = account_number or cfg.octopus_account_number
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

        if not self.api_key:
            raise OctopusEnergyError(
                "Octopus Energy API key is not set. Add OCTOPUS_API_KEY to your "
                ".env (get one at https://octopus.energy/dashboard/developer/)."
            )

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        response = requests.request(
            method,
            url,
            auth=HTTPBasicAuth(self.api_key, ""),
            timeout=self.timeout,
            **kwargs,
        )
        if response.status_code == 401:
            raise OctopusEnergyError("Authentication failed: invalid API key.")
        if response.status_code == 403:
            raise OctopusEnergyError(
                "Authorization failed: API key does not have access to this resource."
            )
        if response.status_code == 404:
            raise OctopusEnergyError(f"Resource not found: {path}")
        response.raise_for_status()
        return response.json()

    def login(self) -> dict:
        """Verify credentials by fetching the configured account.

        Returns the account payload on success and raises
        :class:`OctopusEnergyError` if the API key or account number is invalid.
        """
        if not self.account_number:
            raise OctopusEnergyError(
                "Octopus Energy account number is not set. Add "
                "OCTOPUS_ACCOUNT_NUMBER to your .env (e.g. A-AAAA1111)."
            )
        return self._request("GET", f"/accounts/{self.account_number}/")

    def get_account(self) -> dict:
        return self.login()

    def list_products(self) -> dict:
        return self._request("GET", "/products/")

    def get_electricity_consumption(
        self,
        mpan: str,
        serial_number: str,
        period_from: Optional[str] = None,
        period_to: Optional[str] = None,
        page_size: int = 100,
        group_by: Optional[str] = None,
    ) -> dict:
        params: dict[str, Any] = {"page_size": page_size}
        if period_from:
            params["period_from"] = period_from
        if period_to:
            params["period_to"] = period_to
        if group_by:
            params["group_by"] = group_by
        return self._request(
            "GET",
            f"/electricity-meter-points/{mpan}/meters/{serial_number}/consumption/",
            params=params,
        )

    def get_gas_consumption(
        self,
        mprn: str,
        serial_number: str,
        period_from: Optional[str] = None,
        period_to: Optional[str] = None,
        page_size: int = 100,
        group_by: Optional[str] = None,
    ) -> dict:
        params: dict[str, Any] = {"page_size": page_size}
        if period_from:
            params["period_from"] = period_from
        if period_to:
            params["period_to"] = period_to
        if group_by:
            params["group_by"] = group_by
        return self._request(
            "GET",
            f"/gas-meter-points/{mprn}/meters/{serial_number}/consumption/",
            params=params,
        )


def login() -> str:
    """Log in to Octopus Energy using credentials from the environment.

    Returns a short human-readable status string suitable for surfacing to the
    user or the agent, rather than raising.
    """
    try:
        account = OctopusEnergyClient().login()
    except OctopusEnergyError as e:
        return f"Octopus Energy login failed: {e}"
    except requests.RequestException as e:
        return f"Octopus Energy login failed: network error: {e}"

    number = account.get("number", "unknown")
    properties = account.get("properties", [])
    return (
        f"Logged in to Octopus Energy as account {number} "
        f"({len(properties)} property/properties on file)."
    )
