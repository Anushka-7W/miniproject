import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"
PROPERTIES_CSV = DATA_DIR / "properties.csv"
AGENTS_JSON = DATA_DIR / "agents.json"
RUNTIME_STATE_JSON = DATA_DIR / "runtime_state.json"   # created at runtime
LEADS_LOG = DATA_DIR / "leads_log.jsonl"               # created at runtime (staff-only)
OUTBOX_LOG = DATA_DIR / "outbox.jsonl"                 # created at runtime (staff-only)
DB_PATH = Path(os.getenv("DB_PATH") or (DATA_DIR / "app.db"))

# ---------------- Adaptive questioning ----------------
MIN_QUESTIONS = 2
MAX_QUESTIONS = 6
STOP_AT_REMAINING = 3
SEARCH_THRESHOLD = 6
TOP_N_MATCHES = 3

# ---------------- Optional comments ----------------
MAX_COMMENT_CHARS = 1000
NEAR_METRO_KM = 1.5          # default meaning of "near a metro" when the client gives no distance
BUDGET_STRETCH_PCT = 10      # ranking-only stretch when the client says "slightly higher" without an amount

# ---------------- Availability ----------------
RECOMMENDABLE_AVAILABILITY = ("Available",)

# ---------------- Client-facing restrictions ----------------
# ONLY these fields can ever appear in client-facing output; the planner only asks
# about attributes whose client field is listed here. Add "deposit" to expose deposit.
CLIENT_APPROVED_FIELDS = (
    "location", "bedrooms", "bathrooms", "monthly_rent", "furnishing", "pet_friendly",
    "property_type", "parking", "amenities", "area_sqft", "floor",
    "nearest_metro", "metro_distance_km",
)

# ---------------- Admin security ----------------
ADMIN_SESSION_TTL_MINUTES = int(os.getenv("ADMIN_SESSION_TTL_MINUTES", "60"))
ADMIN_COOKIE_NAME = "admin_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
ADMIN_MAX_FAILED_LOGINS = 5
ADMIN_LOCKOUT_MINUTES = 10
CLIENT_SESSION_TTL_MINUTES = 120

# ---------------- Frontend-ready payload ----------------
SCHEMA_VERSION = "1.1"
CARD_REVEAL_DELAY_MS = 400