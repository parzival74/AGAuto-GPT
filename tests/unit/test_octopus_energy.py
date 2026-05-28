"""Tests for the Octopus Energy client."""
from unittest.mock import MagicMock, patch

import pytest
import requests

from autogpt.commands.octopus_energy import (
    OctopusEnergyClient,
    OctopusEnergyError,
    login,
)


def _mock_response(status_code: int, json_body: dict | None = None) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_body or {}
    resp.raise_for_status = MagicMock()
    if status_code >= 400 and status_code not in (401, 403, 404):
        resp.raise_for_status.side_effect = requests.HTTPError(f"{status_code}")
    return resp


def test_missing_api_key_raises():
    with patch("autogpt.commands.octopus_energy.Config") as cfg_cls:
        cfg_cls.return_value.octopus_api_key = None
        cfg_cls.return_value.octopus_account_number = "A-AAAA1111"
        with pytest.raises(OctopusEnergyError, match="API key is not set"):
            OctopusEnergyClient()


def test_missing_account_number_raises_on_login():
    client = OctopusEnergyClient(api_key="sk_test", account_number=None)
    with pytest.raises(OctopusEnergyError, match="account number is not set"):
        client.login()


def test_login_success_returns_account():
    payload = {"number": "A-AAAA1111", "properties": [{"id": 1}]}
    client = OctopusEnergyClient(api_key="sk_test", account_number="A-AAAA1111")
    with patch(
        "autogpt.commands.octopus_energy.requests.request",
        return_value=_mock_response(200, payload),
    ) as req:
        result = client.login()
    assert result == payload
    called_url = req.call_args.args[1]
    assert called_url.endswith("/accounts/A-AAAA1111/")
    assert req.call_args.kwargs["auth"].username == "sk_test"
    assert req.call_args.kwargs["auth"].password == ""


def test_login_401_raises_auth_error():
    client = OctopusEnergyClient(api_key="bad_key", account_number="A-AAAA1111")
    with patch(
        "autogpt.commands.octopus_energy.requests.request",
        return_value=_mock_response(401),
    ):
        with pytest.raises(OctopusEnergyError, match="Authentication failed"):
            client.login()


def test_login_helper_returns_status_string():
    payload = {"number": "A-AAAA1111", "properties": [{"id": 1}, {"id": 2}]}
    with patch("autogpt.commands.octopus_energy.Config") as cfg_cls:
        cfg_cls.return_value.octopus_api_key = "sk_test"
        cfg_cls.return_value.octopus_account_number = "A-AAAA1111"
        with patch(
            "autogpt.commands.octopus_energy.requests.request",
            return_value=_mock_response(200, payload),
        ):
            msg = login()
    assert "A-AAAA1111" in msg
    assert "2 property" in msg


def test_login_helper_reports_network_error():
    with patch("autogpt.commands.octopus_energy.Config") as cfg_cls:
        cfg_cls.return_value.octopus_api_key = "sk_test"
        cfg_cls.return_value.octopus_account_number = "A-AAAA1111"
        with patch(
            "autogpt.commands.octopus_energy.requests.request",
            side_effect=requests.ConnectionError("boom"),
        ):
            msg = login()
    assert msg.startswith("Octopus Energy login failed: network error")
