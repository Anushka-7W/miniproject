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
LEADS_LOG = DATA_DIR / "leads_log.jsonl"               # created at runtime
OUTBOX_LOG = DATA_DIR / "outbox.jsonl"                 # created at runtime

MAX_FOLLOWUP_QUESTIONS = 5
TOP_N_MATCHES = 3