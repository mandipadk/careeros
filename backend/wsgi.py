"""Dev entrypoint: python backend/wsgi.py"""
import sys
from pathlib import Path

# Ensure the repo root is importable when run as a script (`python backend/wsgi.py`).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config  # noqa: E402
from backend.app import create_app  # noqa: E402

app = create_app()

if __name__ == "__main__":
    # use_reloader on, but the scheduler guard in create_app prevents double-start.
    app.run(host="127.0.0.1", port=config.FLASK_PORT, debug=True)
