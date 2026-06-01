"""Central configuration: paths, env, model routing, CORS."""
import os
from pathlib import Path

from dotenv import load_dotenv

# Repo root = careeros/  (this file is backend/config.py)
ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
SEED_DIR = DATA_DIR / "seed"
SECRETS_DIR = ROOT / "secrets"
DB_PATH = DATA_DIR / "careeros.sqlite"

# Legacy artifact folder — source of truth for reference, never written to.
LEGACY_DIR = ROOT / "Job Offers"

DATA_DIR.mkdir(exist_ok=True)
SECRETS_DIR.mkdir(exist_ok=True)

# ── Secrets / keys (env only, never the DB) ─────────────────────────────
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
HUNTER_API_KEY = os.environ.get("HUNTER_API_KEY", "")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")

GOOGLE_CLIENT_SECRET_FILE = SECRETS_DIR / "google_client_secret.json"
GOOGLE_TOKEN_FILE = SECRETS_DIR / "google_token.json"
GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.readonly",
]
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"
# Local OAuth callback port. 0 = random (fine for Desktop-app clients). Set a
# fixed port (e.g. 8765) if you use a Web client and registered that redirect.
GMAIL_OAUTH_PORT = int(os.environ.get("GMAIL_OAUTH_PORT", "0"))

# ── AI provider + model routing ─────────────────────────────────────────
# Where Claude calls go: the direct Anthropic API, or Anthropic models on
# Google Vertex AI. Vertex uses Application Default Credentials (gcloud auth
# application-default login) — no ANTHROPIC_API_KEY needed.
AI_PROVIDER = os.environ.get("AI_PROVIDER", "anthropic").lower()  # anthropic | vertex

# Vertex settings (only used when AI_PROVIDER=vertex).
VERTEX_PROJECT_ID = (
    os.environ.get("ANTHROPIC_VERTEX_PROJECT_ID")
    or os.environ.get("VERTEX_PROJECT_ID", "")
)
VERTEX_REGION = (
    os.environ.get("CLOUD_ML_REGION")
    or os.environ.get("VERTEX_REGION", "us-east5")
)

# Per-provider default model IDs. Note Vertex uses the `name@YYYYMMDD` form
# while the direct API uses `name-YYYYMMDD` (or bare aliases). Override either
# one explicitly with MODEL_CHEAP / MODEL_SMART in .env.
_DEFAULT_MODELS = {
    "anthropic": {"cheap": "claude-haiku-4-5-20251001", "smart": "claude-sonnet-4-6"},
    "vertex": {"cheap": "claude-haiku-4-5@20251001", "smart": "claude-sonnet-4-5@20250929"},
}
_provider_defaults = _DEFAULT_MODELS.get(AI_PROVIDER, _DEFAULT_MODELS["anthropic"])
MODEL_CHEAP = os.environ.get("MODEL_CHEAP") or _provider_defaults["cheap"]  # scoring, email gen, replies
MODEL_SMART = os.environ.get("MODEL_SMART") or _provider_defaults["smart"]  # ambiguous re-scores, hard reasoning

# ── Server ──────────────────────────────────────────────────────────────
FLASK_PORT = int(os.environ.get("FLASK_PORT", "5001"))
FRONTEND_ORIGIN = os.environ.get("FRONTEND_ORIGIN", "http://localhost:3000")

SQLALCHEMY_DATABASE_URI = f"sqlite:///{DB_PATH}"

# ── Behaviour defaults ──────────────────────────────────────────────────
DEFAULT_FOLLOW_UP_DAYS = 6
