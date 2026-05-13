"""
VJ-LinkProtector Bot — Global Variables Module
Stores runtime globals shared across all handlers.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ─── Environment Variables ───────────────────────────────────────
API_ID = int(os.environ.get("API_ID", "0"))
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = int(os.environ.get("OWNER_ID", "0"))
DATABASE_NAME = os.environ.get("DATABASE_NAME", "vj_protector.db")
SHORTNER_URL = os.environ.get("SHORTNER_URL", "")
SHORTNER_API = os.environ.get("SHORTNER_API", "")
LOG_CHANNEL = int(os.environ.get("LOG_CHANNEL", "0"))

# ─── Runtime Globals (set after bot starts) ─────────────────────
BOT_USERNAME = ""          # Filled in main.py after get_me()
BOT_ID = 0                 # Filled in main.py after get_me()

# ─── In-Memory Conversation States ──────────────────────────────
# Tracks which users are in the middle of a multi-step conversation
# e.g. {"user_id": "batch"} means the user is in batch-upload mode
CONVO_STATE = {}

# ─── Auto-Delete Tracking ───────────────────────────────────────
# Stores {user_id: auto_delete_minutes} so the next file sent
# by that admin will be auto-deleted after N minutes
AUTO_DELETE_SET = {}
