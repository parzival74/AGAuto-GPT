"""Flask app for browsing Octopus Energy consumption.

Credentials are held in a server-side store keyed by a session id cookie, so
the API key never leaves the server process. This is intended to run locally
as a single-user tool — there is no multi-user account model, no persistence
across restarts, and no TLS termination.
"""
from __future__ import annotations

import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import requests
from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from autogpt.commands.octopus_energy import OctopusEnergyClient, OctopusEnergyError

_CREDENTIAL_STORE: dict[str, dict[str, str]] = {}
_SESSION_COOKIE = "octopus_sid"


def _current_creds() -> Optional[dict[str, str]]:
    sid = session.get(_SESSION_COOKIE)
    if not sid:
        return None
    return _CREDENTIAL_STORE.get(sid)


def _require_client() -> OctopusEnergyClient:
    creds = _current_creds()
    if not creds:
        abort(401)
    return OctopusEnergyClient(
        api_key=creds["api_key"], account_number=creds["account_number"]
    )


def _meter_points_from_account(account: dict) -> list[dict]:
    """Flatten an account payload into a list of meters for the dropdown."""
    meters: list[dict] = []
    for prop in account.get("properties", []):
        address = prop.get("address_line_1") or f"Property {prop.get('id', '')}"
        for emp in prop.get("electricity_meter_points", []):
            mpan = emp.get("mpan")
            for meter in emp.get("meters", []):
                meters.append(
                    {
                        "fuel": "electricity",
                        "identifier": mpan,
                        "serial_number": meter.get("serial_number"),
                        "label": f"Electricity — {address} ({mpan})",
                    }
                )
        for gmp in prop.get("gas_meter_points", []):
            mprn = gmp.get("mprn")
            for meter in gmp.get("meters", []):
                meters.append(
                    {
                        "fuel": "gas",
                        "identifier": mprn,
                        "serial_number": meter.get("serial_number"),
                        "label": f"Gas — {address} ({mprn})",
                    }
                )
    return meters


def _fetch_consumption(
    client: OctopusEnergyClient,
    fuel: str,
    identifier: str,
    serial_number: str,
    period_from: str,
    period_to: str,
    group_by: Optional[str],
) -> dict:
    if fuel == "electricity":
        return client.get_electricity_consumption(
            mpan=identifier,
            serial_number=serial_number,
            period_from=period_from,
            period_to=period_to,
            group_by=group_by,
            page_size=25000,
        )
    if fuel == "gas":
        return client.get_gas_consumption(
            mprn=identifier,
            serial_number=serial_number,
            period_from=period_from,
            period_to=period_to,
            group_by=group_by,
            page_size=25000,
        )
    raise OctopusEnergyError(f"Unknown fuel type: {fuel}")


def _basic_auth_challenge() -> Response:
    return Response(
        "Authentication required.\n",
        status=401,
        headers={"WWW-Authenticate": 'Basic realm="Octopus Energy Viewer"'},
    )


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )

    app_username = os.getenv("APP_USERNAME")
    app_password = os.getenv("APP_PASSWORD")
    basic_auth_enabled = bool(app_username and app_password)

    @app.before_request
    def _require_basic_auth():
        if not basic_auth_enabled:
            return None
        auth = request.authorization
        if (
            auth is None
            or auth.type != "basic"
            or not secrets.compare_digest(auth.username or "", app_username)
            or not secrets.compare_digest(auth.password or "", app_password)
        ):
            return _basic_auth_challenge()
        return None

    @app.route("/")
    def index():
        if _current_creds() is None:
            return redirect(url_for("login"))
        return redirect(url_for("dashboard"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            api_key = (request.form.get("api_key") or "").strip()
            account_number = (request.form.get("account_number") or "").strip().upper()
            if not api_key or not account_number:
                return render_template(
                    "login.html",
                    error="Both API key and account number are required.",
                )
            try:
                OctopusEnergyClient(
                    api_key=api_key, account_number=account_number
                ).login()
            except OctopusEnergyError as e:
                return render_template("login.html", error=str(e))
            except requests.RequestException as e:
                return render_template(
                    "login.html", error=f"Network error contacting Octopus Energy: {e}"
                )

            sid = uuid.uuid4().hex
            _CREDENTIAL_STORE[sid] = {
                "api_key": api_key,
                "account_number": account_number,
            }
            session[_SESSION_COOKIE] = sid
            return redirect(url_for("dashboard"))
        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    def logout():
        sid = session.pop(_SESSION_COOKIE, None)
        if sid:
            _CREDENTIAL_STORE.pop(sid, None)
        return redirect(url_for("login"))

    @app.route("/dashboard")
    def dashboard():
        creds = _current_creds()
        if not creds:
            return redirect(url_for("login"))
        return render_template(
            "dashboard.html", account_number=creds["account_number"]
        )

    @app.route("/api/meters")
    def api_meters():
        client = _require_client()
        try:
            account = client.get_account()
        except OctopusEnergyError as e:
            return jsonify({"error": str(e)}), 502
        return jsonify({"meters": _meter_points_from_account(account)})

    @app.route("/api/consumption")
    def api_consumption():
        client = _require_client()
        fuel = request.args.get("fuel", "electricity")
        identifier = request.args.get("identifier")
        serial_number = request.args.get("serial_number")
        granularity = request.args.get("granularity", "halfhour")

        if not identifier or not serial_number:
            return jsonify({"error": "identifier and serial_number are required"}), 400

        now = datetime.now(timezone.utc)
        if granularity == "halfhour":
            period_from = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
            period_to = now.strftime("%Y-%m-%dT%H:%M:%SZ")
            group_by = None
        elif granularity == "day":
            period_from = (now - timedelta(days=30)).strftime("%Y-%m-%dT00:00:00Z")
            period_to = now.strftime("%Y-%m-%dT%H:%M:%SZ")
            group_by = "day"
        else:
            return jsonify({"error": f"unsupported granularity: {granularity}"}), 400

        try:
            payload = _fetch_consumption(
                client,
                fuel=fuel,
                identifier=identifier,
                serial_number=serial_number,
                period_from=period_from,
                period_to=period_to,
                group_by=group_by,
            )
        except OctopusEnergyError as e:
            return jsonify({"error": str(e)}), 502

        results = list(reversed(payload.get("results", [])))
        return jsonify(
            {
                "granularity": granularity,
                "fuel": fuel,
                "points": [
                    {
                        "interval_start": r.get("interval_start"),
                        "interval_end": r.get("interval_end"),
                        "consumption": r.get("consumption"),
                    }
                    for r in results
                ],
            }
        )

    @app.errorhandler(401)
    def unauthorized(_e):
        if request.path.startswith("/api/"):
            return jsonify({"error": "not logged in"}), 401
        return redirect(url_for("login"))

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5005, debug=False)
