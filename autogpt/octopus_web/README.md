# Octopus Energy Viewer

A small Flask app that logs in to the Octopus Energy REST API with your own
credentials and charts your half-hourly + daily consumption.

## Run locally

```bash
pip install -r autogpt/octopus_web/requirements.txt
python -m autogpt.octopus_web
# → http://127.0.0.1:5005
```

Optional env vars:

| Variable           | Purpose                                                  |
| ------------------ | -------------------------------------------------------- |
| `APP_USERNAME`     | Enables HTTP Basic Auth gate (set both to enable)        |
| `APP_PASSWORD`     | "                                                        |
| `FLASK_SECRET_KEY` | Stable session signing key (auto-generated if unset)     |
| `OCTOPUS_WEB_HOST` | Bind host (default `127.0.0.1`)                          |
| `OCTOPUS_WEB_PORT` | Bind port (default `5005`)                               |

## Deploy to Fly.io

One-time setup:

```bash
# Install flyctl: https://fly.io/docs/hands-on/install-flyctl/
flyctl auth login
```

From the repo root:

```bash
# 1. Register the app (edit the `app = "..."` line in fly.toml first to a
#    name no one else has taken).
flyctl launch --no-deploy --copy-config --config autogpt/octopus_web/fly.toml

# 2. Set the auth + signing secrets.
flyctl secrets set \
  APP_USERNAME=you \
  APP_PASSWORD="$(openssl rand -base64 24)" \
  FLASK_SECRET_KEY="$(openssl rand -hex 32)" \
  --config autogpt/octopus_web/fly.toml

# 3. Deploy.
flyctl deploy --config autogpt/octopus_web/fly.toml
```

After deploy you get a URL like `https://octopus-energy-viewer.fly.dev`. The
browser will prompt for the `APP_USERNAME` / `APP_PASSWORD` you set, then the
Octopus login form. Credentials live in the server's memory only and are
wiped on machine restart (which on the free tier happens when idle and on
each deploy).

## Architecture

- `app.py` — Flask app factory, routes, and Basic Auth middleware.
- `wsgi.py` — Gunicorn entry point used in production.
- `templates/`, `static/` — minimal UI (Chart.js loaded from CDN).
- Octopus API client lives at `autogpt/commands/octopus_energy.py`.
