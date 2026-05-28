FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080

WORKDIR /app

COPY autogpt/octopus_web/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY autogpt/__init__.py /app/autogpt/__init__.py
COPY autogpt/commands/__init__.py /app/autogpt/commands/__init__.py
COPY autogpt/commands/octopus_energy.py /app/autogpt/commands/octopus_energy.py
COPY autogpt/octopus_web /app/autogpt/octopus_web

RUN useradd --create-home --uid 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8080

CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "--timeout", "60", "autogpt.octopus_web.wsgi:app"]
