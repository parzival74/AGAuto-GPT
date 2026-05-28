"""Gunicorn entry point: ``gunicorn autogpt.octopus_web.wsgi:app``."""
from autogpt.octopus_web.app import create_app

app = create_app()
