"""
VJ-LinkProtector Bot — Entry Point
Registers all handlers, starts a health-check web server (for Render),
and runs the Pyrogram client.
"""
import os
import asyncio
import logging
import time as _time
from datetime import datetime
import pytz

from aiohttp import web

from bot.client import app
from bot import OWNER_ID, LOG_CHANNEL, BOT_USERNAME, BOT_ID

# ─── Import Handlers ─────────────────────────────────────────────
from bot.handlers.user import register_user_handlers
from bot.handlers.file_store import register_file_store_handlers
from bot.handlers.link_protector import register_link_protector_handlers
from bot.handlers.admin import register_admin_handlers
from bot.handlers.callbacks import register_callback_handlers

# ─── Import Database (ensures tables are created) ────────────────
from bot.database import init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s — %(name)s — %(levelname)s — %(message)s",
)
logging.getLogger("pyrogram").setLevel(logging.ERROR)
logger = logging.getLogger(__name__)

# ─── Uptime Tracker ──────────────────────────────────────────────
START_TIME = _time.time()


# ═══════════════════════════════════════════════════════════════════
#  Health-Check Web Server (Required for Render Deployment)
#  Render requires the process to bind to $PORT within 60 seconds.
#  We run a tiny aiohttp server alongside the bot to satisfy this.
# ═══════════════════════════════════════════════════════════════════

def get_readable_time(seconds: int) -> str:
    """Convert seconds to a human-readable uptime string."""
    count = 0
    readable_time = ""
    time_list = []
    time_suffix_list = ["s", "m", "h", " days"]
    while count < 4:
        count += 1
        if count < 3:
            remainder, result = divmod(seconds, 60)
        else:
            remainder, result = divmod(seconds, 24)
        if seconds == 0 and remainder == 0:
            break
        time_list.append(int(result))
        seconds = int(remainder)
    for x in range(len(time_list)):
        time_list[x] = str(time_list[x]) + time_suffix_list[x]
    if len(time_list) == 4:
        readable_time += time_list.pop() + ", "
    time_list.reverse()
    readable_time += ": ".join(time_list)
    return readable_time


async def health_handler(request):
    """Root endpoint — returns bot status as JSON."""
    uptime = get_readable_time(int(_time.time() - START_TIME))
    return web.json_response({
        "status": "running",
        "bot": f"@{BOT_USERNAME}" if BOT_USERNAME else "starting...",
        "uptime": uptime,
    })


async def create_web_app():
    """Build the aiohttp web application for Render health checks."""
    web_app = web.Application(client_max_size=30_000_000)
    web_app.add_routes([
        web.get("/", health_handler, allow_head=True),
        web.get("/health", health_handler, allow_head=True),
    ])
    return web_app


# ═══════════════════════════════════════════════════════════════════
#  Main Bot Bootstrap
# ═══════════════════════════════════════════════════════════════════

async def main():
    """Bootstrap the bot: init DB → start web server → register handlers → start bot → idle."""
    logger.info("Initializing VJ-LinkProtector Bot...")

    # 1) Create SQLite tables
    init_db()
    logger.info("Database tables ready.")

    # 2) Start the health-check web server FIRST (Render needs $PORT bound within 60s)
    port = int(os.environ.get("PORT", 8080))
    web_app = await create_web_app()
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info("Health-check web server running on port %s", port)

    # 3) Start the Pyrogram client
    await app.start()
    bot_info = await app.get_me()

    # 4) Store runtime globals
    import bot as bot_globals
    bot_globals.BOT_USERNAME = bot_info.username
    bot_globals.BOT_ID = bot_info.id

    logger.info("Bot Started as @%s (ID: %s)", bot_info.username, bot_info.id)

    # 5) Register all handler groups
    register_user_handlers(app)
    register_file_store_handlers(app)
    register_link_protector_handlers(app)
    register_admin_handlers(app)
    register_callback_handlers(app)
    logger.info("All handlers registered.")

    # 6) Notify log channel
    tz = pytz.timezone("Asia/Kolkata")
    now = datetime.now(tz)
    try:
        await app.send_message(
            chat_id=LOG_CHANNEL,
            text=(
                "<b>Bot Restarted!</b>\n\n"
                f"📅 Date: <code>{now.strftime('%Y-%m-%d')}</code>\n"
                f"⏰ Time: <code>{now.strftime('%H:%M:%S %p')}</code>\n"
                f"🤖 Bot: @{bot_info.username}\n"
                f"🌐 Deploy: Render"
            ),
        )
    except Exception:
        logger.warning("Could not send restart log (LOG_CHANNEL may not be set).")

    # 7) Run until stopped
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
