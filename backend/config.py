import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

DATA_DIR = BASE_DIR / "data"
PROPERTIES_CSV = DATA_DIR / "properties.csv"
AGENTS_JSON = DATA_DIR / "agents.json"
RUNTIME_STATE_JSON = DATA_DIR / "runtime_state.json"   # created at runtime
LEADS_LOG = DATA_DIR / "leads_log.jsonl"               # created at runtime (staff-only)
OUTBOX_LOG = DATA_DIR / "outbox.jsonl"                 # created at runtime (staff-only)

# ---------------- Adaptive questioning ----------------
MIN_QUESTIONS = 2          # always ask at least this many (if anything is askable)
MAX_QUESTIONS = 6          # never ask more than this
STOP_AT_REMAINING = 3      # stop asking once this few properties remain (after MIN_QUESTIONS)
SEARCH_THRESHOLD = 6       # menus with more options than this support type-to-search
TOP_N_MATCHES = 3          # number of recommendation cards produced

# ---------------- Client-facing restrictions ----------------
# ONLY these fields can ever appear in client-facing output, and the planner only
# asks questions about attributes whose client field is listed here.
# Add "deposit" to expose security deposit to clients.
CLIENT_APPROVED_FIELDS = (
    "location",
    "bedrooms",
    "bathrooms",
    "monthly_rent",
    "furnishing",
    "pet_friendly",
    "property_type",
)

# ---------------- Frontend-ready payload ----------------
SCHEMA_VERSION = "1.0"
CARD_REVEAL_DELAY_MS = 400   # hint for a future frontend; also the terminal pause between cards