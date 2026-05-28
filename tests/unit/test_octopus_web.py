"""Tests for the Octopus Energy web app."""
from unittest.mock import MagicMock, patch

import pytest
import requests

from autogpt.octopus_web.app import _meter_points_from_account, create_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("APP_USERNAME", raising=False)
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


@pytest.fixture
def gated_client(monkeypatch):
    monkeypatch.setenv("APP_USERNAME", "alice")
    monkeypatch.setenv("APP_PASSWORD", "s3cret")
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def _mock_response(status_code: int, json_body: dict | None = None) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_body or {}
    resp.raise_for_status = MagicMock()
    return resp


def test_meter_points_flattens_account():
    account = {
        "properties": [
            {
                "id": 1,
                "address_line_1": "10 Downing St",
                "electricity_meter_points": [
                    {
                        "mpan": "1234567890",
                        "meters": [{"serial_number": "E-SERIAL"}],
                    }
                ],
                "gas_meter_points": [
                    {
                        "mprn": "9876543210",
                        "meters": [{"serial_number": "G-SERIAL"}],
                    }
                ],
            }
        ]
    }
    meters = _meter_points_from_account(account)
    assert len(meters) == 2
    assert meters[0]["fuel"] == "electricity"
    assert meters[0]["identifier"] == "1234567890"
    assert meters[1]["fuel"] == "gas"
    assert meters[1]["identifier"] == "9876543210"


def test_index_redirects_to_login_when_anonymous(client):
    response = client.get("/")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_login_get_renders_form(client):
    response = client.get("/login")
    assert response.status_code == 200
    assert b"API key" in response.data
    assert b"Account number" in response.data


def test_login_post_missing_fields_shows_error(client):
    response = client.post("/login", data={"api_key": "", "account_number": ""})
    assert response.status_code == 200
    assert b"required" in response.data.lower()


def test_login_post_invalid_key_shows_error(client):
    with patch(
        "autogpt.commands.octopus_energy.requests.request",
        return_value=_mock_response(401),
    ):
        response = client.post(
            "/login",
            data={"api_key": "bad_key", "account_number": "A-AAAA1111"},
        )
    assert response.status_code == 200
    assert b"Authentication failed" in response.data


def test_login_post_network_error_shows_error(client):
    with patch(
        "autogpt.commands.octopus_energy.requests.request",
        side_effect=requests.ConnectionError("boom"),
    ):
        response = client.post(
            "/login",
            data={"api_key": "sk_test", "account_number": "A-AAAA1111"},
        )
    assert response.status_code == 200
    assert b"Network error" in response.data


def test_login_post_success_redirects_to_dashboard(client):
    account_payload = {"number": "A-AAAA1111", "properties": []}
    with patch(
        "autogpt.commands.octopus_energy.requests.request",
        return_value=_mock_response(200, account_payload),
    ):
        response = client.post(
            "/login",
            data={"api_key": "sk_test", "account_number": "A-AAAA1111"},
        )
    assert response.status_code == 302
    assert "/dashboard" in response.headers["Location"]


def test_dashboard_requires_login(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_api_meters_requires_login(client):
    response = client.get("/api/meters")
    assert response.status_code == 401
    assert response.json == {"error": "not logged in"}


def test_basic_auth_required_when_env_vars_set(gated_client):
    response = gated_client.get("/login")
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Basic")


def test_basic_auth_rejects_wrong_password(gated_client):
    from base64 import b64encode

    bad = b64encode(b"alice:wrong").decode()
    response = gated_client.get("/login", headers={"Authorization": f"Basic {bad}"})
    assert response.status_code == 401


def test_basic_auth_accepts_correct_credentials(gated_client):
    from base64 import b64encode

    good = b64encode(b"alice:s3cret").decode()
    response = gated_client.get(
        "/login", headers={"Authorization": f"Basic {good}"}
    )
    assert response.status_code == 200
    assert b"API key" in response.data


def test_full_flow_login_then_consumption(client):
    account_payload = {
        "number": "A-AAAA1111",
        "properties": [
            {
                "id": 1,
                "address_line_1": "Test Address",
                "electricity_meter_points": [
                    {"mpan": "111", "meters": [{"serial_number": "S1"}]}
                ],
                "gas_meter_points": [],
            }
        ],
    }
    consumption_payload = {
        "results": [
            {
                "interval_start": "2026-05-28T00:00:00Z",
                "interval_end": "2026-05-28T00:30:00Z",
                "consumption": 0.42,
            }
        ]
    }
    with patch(
        "autogpt.commands.octopus_energy.requests.request",
        return_value=_mock_response(200, account_payload),
    ):
        login_resp = client.post(
            "/login",
            data={"api_key": "sk_test", "account_number": "A-AAAA1111"},
        )
    assert login_resp.status_code == 302

    with patch(
        "autogpt.commands.octopus_energy.requests.request",
        return_value=_mock_response(200, account_payload),
    ):
        meters_resp = client.get("/api/meters")
    assert meters_resp.status_code == 200
    assert len(meters_resp.json["meters"]) == 1

    with patch(
        "autogpt.commands.octopus_energy.requests.request",
        return_value=_mock_response(200, consumption_payload),
    ):
        cons_resp = client.get(
            "/api/consumption?fuel=electricity&identifier=111&serial_number=S1&granularity=halfhour"
        )
    assert cons_resp.status_code == 200
    assert cons_resp.json["points"][0]["consumption"] == 0.42

    logout_resp = client.post("/logout")
    assert logout_resp.status_code == 302
    after = client.get("/dashboard")
    assert after.status_code == 302
    assert "/login" in after.headers["Location"]
