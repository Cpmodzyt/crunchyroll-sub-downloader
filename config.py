import os, uuid

# Crunchyroll — all secrets come from the environment; nothing is hardcoded.
ETP_RT = os.environ.get("CR_ETP_RT", "")
# Public Crunchyroll web-client auth header (not a secret).
CR_AUTH = os.environ.get("CR_AUTH", "Basic bm9haWhkZXZtXzZpeWcwYThsMHE6")

# Optional Bright Data ISP proxy — set all three to enable proxy rotation.
_BRD_USER = os.environ.get("BRIGHTDATA_USER", "")
_BRD_PASS = os.environ.get("BRIGHTDATA_PASS", "")
_BRD_HOST = os.environ.get("BRIGHTDATA_HOST", "brd.superproxy.io:33335")

def fresh_proxy():
    if not _BRD_USER or not _BRD_PASS:
        return ""
    session_id = uuid.uuid4().hex[:12]
    return f"http://{_BRD_USER}-session-{session_id}:{_BRD_PASS}@{_BRD_HOST}"

# Paths (override for your machine)
CRDL_PATH = os.environ.get("CRDL_PATH", "./crdl")
WORK_DIR = os.environ.get("WORK_DIR", "./tmp")
DB_PATH = os.environ.get("DB_PATH", "./subs.db")

# GitHub (used only when pushing releases)
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")

# Cloudflare R2 (optional storage backend)
R2_ACCOUNT_ID = os.environ.get("R2_ACCOUNT_ID", "")
R2_ACCESS_KEY = os.environ.get("R2_ACCESS_KEY", "")
R2_SECRET_KEY = os.environ.get("R2_SECRET_KEY", "")
R2_BUCKET = os.environ.get("R2_BUCKET", "")
R2_PUBLIC_URL = os.environ.get("R2_PUBLIC_URL", "")

# Delays
DOWNLOAD_DELAY = int(os.environ.get("DOWNLOAD_DELAY", "5"))
BETWEEN_EPISODES = int(os.environ.get("BETWEEN_EPISODES", "60"))
BETWEEN_ANIME = int(os.environ.get("BETWEEN_ANIME", "10"))

# Languages
EN_LANG = "en-US"
SI_LANG = "si-LK"
