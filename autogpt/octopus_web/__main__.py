"""Run the Octopus Energy web app: ``python -m autogpt.octopus_web``."""
from autogpt.octopus_web.app import create_app

if __name__ == "__main__":
    import os

    host = os.getenv("OCTOPUS_WEB_HOST", "127.0.0.1")
    port = int(os.getenv("OCTOPUS_WEB_PORT", "5005"))
    create_app().run(host=host, port=port, debug=False)
