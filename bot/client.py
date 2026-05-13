"""
VJ-LinkProtector Bot — Pyrogram Client Initialization
Creates and configures the single Pyrogram Client used by all handlers.
"""
from pyrogram import Client
from bot import API_ID, API_HASH, BOT_TOKEN

# Single Pyrogram client instance.
# Handlers are registered manually in main.py rather than via the
# plugins= parameter so we have full control over import order.
app = Client(
    name="vj_protector_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    workers=100,
    sleep_threshold=5,
)
