import os
from pathlib import Path
from dotenv import load_dotenv

# Try loading from local .env, then from repo root (../.env), then ../Tender/.env
BASE_DIR = Path(__file__).resolve().parent
local_env = BASE_DIR / ".env"
root_env = BASE_DIR.parent / ".env"
parent_tender_env = BASE_DIR.parent / "Tender" / ".env"

if local_env.exists():
    load_dotenv(dotenv_path=local_env)
elif root_env.exists():
    load_dotenv(dotenv_path=root_env)
elif parent_tender_env.exists():
    load_dotenv(dotenv_path=parent_tender_env)
else:
    load_dotenv()

# =====================================================================
# 1. Database & Storage Configuration
# =====================================================================
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", str(BASE_DIR / "consint_tenders.db"))).resolve()
DOWNLOADS_DIR = Path(os.getenv("DOWNLOADS_DIR", str(BASE_DIR / "downloads"))).resolve()
EXPORTS_DIR = Path(os.getenv("EXPORTS_DIR", str(BASE_DIR / "exports"))).resolve()
LOGS_DIR = Path(os.getenv("LOGS_DIR", str(BASE_DIR / "logs"))).resolve()

DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# Master Data Excel & Keywords CSV
MASTER_DIR = BASE_DIR.parent / "master"
DEFAULT_EXCEL_PATH = str(MASTER_DIR / "India_Tender_Portals.xlsx")
EXCEL_PATH = os.getenv("EXCEL_PATH", DEFAULT_EXCEL_PATH)

DEFAULT_KEYWORDS_CSV = str(MASTER_DIR / "consint_tender_keywords_titles.csv")
KEYWORDS_CSV_PATH = os.getenv("KEYWORDS_CSV_PATH", DEFAULT_KEYWORDS_CSV)

# =====================================================================
# 2. Fuzzy Matching & Similarity Search Configuration
# =====================================================================
# Matching mode: 'fuzzy' (similarity search), 'hybrid' (fuzzy + regex), or 'exact'
MATCH_MODE = os.getenv("MATCH_MODE", "fuzzy").lower()

# Minimum similarity threshold for fuzzy matching (0 to 100)
# Recommended: 82 for general phrases, 88 for short phrases
FUZZY_THRESHOLD = float(os.getenv("FUZZY_THRESHOLD", "82.0"))

# Acronym handling: strict case-sensitivity to avoid false positives (e.g. EMR vs chemistry)
CASE_SENSITIVE_ACRONYMS = os.getenv("CASE_SENSITIVE_ACRONYMS", "true").lower() in ("true", "1", "yes")

# Minimum acronym similarity threshold (0 to 100)
ACRONYM_SIMILARITY_THRESHOLD = float(os.getenv("ACRONYM_SIMILARITY_THRESHOLD", "90.0"))

# =====================================================================
# 3. AI Vision / CAPTCHA Solver Configuration
# =====================================================================
# AI Provider: 'auto' (Gemini with Qwen vLLM fallback), 'gemini', 'qwen', or 'vllm'
AI_PROVIDER = os.getenv("AI_PROVIDER", "auto").lower()

# Google Gemini API Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3-flash-preview")

# Qwen / Private vLLM Configuration
VLM_BASE = os.getenv("VLM_BASE", os.getenv("QWEN_BASE_URL", "https://reportspp.hitpa.co.in/api/vllm/v1"))
VLM_KEY = os.getenv("VLM_KEY", os.getenv("QWEN_API_KEY", ""))
VLM_MODEL = os.getenv("VLM_MODEL", os.getenv("QWEN_MODEL", "qwen3.5-vl"))
VLM_MAX_TOKENS = int(os.getenv("VLM_MAX_TOKENS", "1200"))
VLM_TIMEOUT = int(os.getenv("VLM_TIMEOUT", "360"))
VLM_DISABLE_THINKING = os.getenv("VLM_DISABLE_THINKING", "true").lower() in ("true", "1", "yes")
VLM_VERIFY_SSL = os.getenv("VLM_VERIFY_SSL", "false").lower() in ("true", "1", "yes")

# Backwards compatibility aliases
QWEN_API_KEY = VLM_KEY
QWEN_BASE_URL = VLM_BASE
QWEN_MODEL = VLM_MODEL

# =====================================================================
# 4. Scraper Engine Configuration
# =====================================================================
HEADLESS = os.getenv("HEADLESS", "true").lower() in ("true", "1", "yes")
SCRAPER_TIMEOUT_MS = int(os.getenv("SCRAPER_TIMEOUT_MS", "45000"))
MAX_CAPTCHA_RETRIES = int(os.getenv("MAX_CAPTCHA_RETRIES", "5"))
DEFAULT_LIMIT = int(os.getenv("DEFAULT_LIMIT", "20"))
DEFAULT_MAX_PAGES = int(os.getenv("MAX_PAGES", "0"))

# Multi-Stage In-Browser Filtering & Document Handling
# Stage 1: Suppress obviously irrelevant tenders directly from listing table text
SUPPRESS_IRRELEVANT_ON_LISTING = os.getenv("SUPPRESS_IRRELEVANT_ON_LISTING", "true").lower() in ("true", "1", "yes")
# Stage 4: Peek document text temporarily in-memory and delete immediately (zero disk retention)
PEEK_TRANSIENT_DOCS = os.getenv("PEEK_TRANSIENT_DOCS", "false").lower() in ("true", "1", "yes")
# Permanent disk storage of documents (disabled by default as requested)
PERMANENT_DOC_DOWNLOAD = os.getenv("PERMANENT_DOC_DOWNLOAD", "false").lower() in ("true", "1", "yes")

# =====================================================================
# 5. Daily Cron Pipeline & Scheduling Configuration
# =====================================================================
CRON_SCHEDULE_TIME = os.getenv("CRON_SCHEDULE_TIME", "06:00")
CRON_LIMIT_PER_PORTAL = int(os.getenv("CRON_LIMIT_PER_PORTAL", "15"))
AUTO_DEEP_SPECS_ON_MATCH = os.getenv("AUTO_DEEP_SPECS_ON_MATCH", "true").lower() in ("true", "1", "yes")
DOWNLOAD_DOCS_ON_MATCH = os.getenv("DOWNLOAD_DOCS_ON_MATCH", "false").lower() in ("true", "1", "yes")

# Priority portal IDs scanned in daily incremental cronjob
DEFAULT_PRIORITY_PORTALS = (
    "central_portal_cppp_etenders_central_psus_and_autonomous_bodies,"
    "central_portal_government_e-marketplace_gem,"
    "state_karnataka,"
    "state_maharashtra,"
    "state_uttar_pradesh,"
    "state_tamil_nadu,"
    "state_west_bengal,"
    "state_rajasthan,"
    "state_kerala,"
    "central_organisation_isro,"
    "central_psu_nhpc,"
    "central_psu_bsnl"
)
raw_portals = os.getenv("PRIORITY_PORTALS", DEFAULT_PRIORITY_PORTALS)
PRIORITY_PORTALS = [p.strip() for p in raw_portals.split(",") if p.strip()]

# =====================================================================
# 6. Notifications & Alerting Configuration
# =====================================================================
ALERT_EMAIL_ENABLED = os.getenv("ALERT_EMAIL_ENABLED", "false").lower() in ("true", "1", "yes")
ALERT_EMAIL = os.getenv("ALERT_EMAIL", "")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD", "")
RECEIVER_EMAIL = os.getenv("RECEIVER_EMAIL", "")
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))

# Optional Webhook Alerting (Slack / Microsoft Teams / Discord)
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "")

# =====================================================================
# 7. Web Application / Server Configuration
# =====================================================================
APP_HOST = os.getenv("APP_HOST", "0.0.0.0")
APP_PORT = int(os.getenv("APP_PORT", "8501"))
