import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
local_env = BASE_DIR / ".env"
root_env = BASE_DIR.parent / ".env"
if local_env.exists():
    load_dotenv(dotenv_path=local_env)
elif root_env.exists():
    load_dotenv(dotenv_path=root_env)
else:
    load_dotenv()

# UNGM URLs
BASE_URL = os.getenv("UNGM_BASE_URL", "https://www.ungm.org")
NOTICES_URL = os.getenv("UNGM_NOTICES_URL", f"{BASE_URL}/Public/Notice")
SEARCH_URL = os.getenv("UNGM_SEARCH_URL", f"{BASE_URL}/Public/Notice/Search")
POPUP_URL = os.getenv("UNGM_POPUP_URL", f"{BASE_URL}/Public/Notice/Popup")
VIEW_DOCUMENT_URL = os.getenv("UNGM_VIEW_DOC_URL", f"{BASE_URL}/Public/Notice/ViewDocument")
DOWNLOAD_DOCUMENT_URL = os.getenv("UNGM_DOWNLOAD_DOC_URL", f"{BASE_URL}/Public/Notice/DownloadDocument")

# Scraper settings
PAGE_SIZE = 15  # Fixed by UNGM backend (other values trigger 400 Bad Request)
DEFAULT_MAX_PAGES = int(os.getenv("MAX_PAGES", "5"))
DEFAULT_DOWNLOAD_DIR = os.getenv("DOWNLOAD_DIR", "./downloads")

# Email notification settings
SENDER_EMAIL = os.getenv("ALERT_EMAIL")
SENDER_PASSWORD = os.getenv("EMAIL_PASSWORD")
RECEIVER_EMAIL = os.getenv("RECEIVER_EMAIL")
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))

# Common UN Agencies mapping (Name -> UNGM ID)
COMMON_AGENCIES = {
    "UNDP": "26",
    "UNICEF": "28",
    "WHO": "35",
    "FAO": "15",
    "UNHCR": "27",
    "WFP": "34",
    "UNOPS": "31",
    "UN Secretariat": "25",
    "UNFPA": "29",
    "IAEA": "17",
    "ILO": "19",
    "UNESCO": "30",
    "UNIDO": "32",
    "ITU": "22",
    "IOM": "2801",
    "UN Women": "2802",
    "UNEP": "44",
    "UN-Habitat": "45"
}

# Common Notice Types
NOTICE_TYPES = [
    "Request for proposal",
    "Invitation to bid",
    "Request for EOI",
    "Request for quotation",
    "Request for pre-qualification",
    "Request for information",
    "Grant support-call for proposal",
    "Pre-bid notice",
    "Call for individual consultants"
]
