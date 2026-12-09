import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"
PROPERTIES_CSV = DATA_DIR / "properties.csv"
AGENTS_JSON = DATA_DIR / "agents.json"
RUNTIME_STATE_JSON = DATA_DIR / "runtime_state.json"   # legacy; workloads now come from the database
LEADS_LOG = DATA_DIR / "leads_log.jsonl"               # created at runtime (staff-only)
OUTBOX_LOG = DATA_DIR / "outbox.jsonl"                 # created at runtime (staff-only)
DB_PATH = Path(os.getenv("DB_PATH") or (DATA_DIR / "app.db"))

# ---------------- Adaptive questioning ----------------
MIN_QUESTIONS = max(1, _int("MIN_QUESTIONS", 6))       # always asked, whatever the dataset size
MAX_QUESTIONS = max(MIN_QUESTIONS, _int("MAX_QUESTIONS", 8))
STOP_AT_REMAINING = 3            # after the minimum, stop once this few homes remain
PREFERENCE_MODE_AT = 5           # at or below this many homes, questions rank instead of filter
TARGET_SHARE = 0.5               # planner prefers questions that keep about half the homes
SEARCH_THRESHOLD = 6
TOP_N_MATCHES = 3
ALTERNATIVES_N = 3

# ---------------- Optional comments ----------------
MAX_COMMENT_CHARS = 1000
NEAR_METRO_KM = 1.5
BUDGET_STRETCH_PCT = 10

# ---------------- Availability ----------------
RECOMMENDABLE_AVAILABILITY = ("Available",)

# ---------------- Client-facing restrictions ----------------
CLIENT_APPROVED_FIELDS = (
    "location", "bedrooms", "bathrooms", "monthly_rent", "furnishing", "pet_friendly",
    "property_type", "parking", "amenities", "area_sqft", "floor",
    "nearest_metro", "metro_distance_km",
)

# ---------------- Agent assignment ----------------
AGENT_MAX_ACTIVE_LEADS = _int("AGENT_MAX_ACTIVE_LEADS", 20)   # hard cap for automatic assignment
AGENT_LOAD_TOLERANCE = _int("AGENT_LOAD_TOLERANCE", 2)        # how far above the lowest workload a better-fit agent may be
PROPERTY_MAX_ACTIVE_CLAIMS = _int("PROPERTY_MAX_ACTIVE_CLAIMS", 3)
AGENT_CONTACT_WINDOW = "within one working day"
OFFICE_MAP_URL = os.getenv("OFFICE_MAP_URL", "https://share.google/0MlS2KE1toOlaz1bl")
OFFICE_LABEL = os.getenv("OFFICE_LABEL", "Visit our office")
OFFICE_PHONE = os.getenv("OFFICE_PHONE", "")

# ---------------- Admin security ----------------
ADMIN_SESSION_TTL_MINUTES = _int("ADMIN_SESSION_TTL_MINUTES", 60)
ADMIN_COOKIE_NAME = "admin_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
ADMIN_MAX_FAILED_LOGINS = 5
ADMIN_LOCKOUT_MINUTES = 10
CLIENT_SESSION_TTL_MINUTES = 120
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]

# ---------------- Frontend-ready payload ----------------
SCHEMA_VERSION = "1.2"
CARD_REVEAL_DELAY_MS = 400
CLIENT_POLL_INTERVAL_MS = 15000