"""
VJ-LinkProtector Bot — Link Protector Handler
Handles:
  • /genlink  — Generate a single-use proxy link (normal invite)
  • /reqlink  — Generate a request-mode proxy link
  • /bulklink — Generate multiple proxy links at once
  • /approveone — Enable auto-approve for a protect channel
  • /approveoff — Disable auto-approve for a protect channel
  • /reqtime  — Set default expiry time for proxy links
  • on_chat_join_request — Auto-approve join requests when enabled
"""
import asyncio
import logging
import time
from typing import Optional

from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from bot import database as db, BOT_USERNAME, CONVO_STATE
from bot.utils import generate_link_id, parse_minutes

logger = logging.getLogger(__name__)

# Default expiry for proxy links (0 = no expiry). Can be overridden with /reqtime.
DEFAULT_LINK_EXPIRY_MINUTES = 0

# Per-admin temporary settings: {user_id: expiry_minutes}
ADMIN_EXPIRY_SETTINGS = {}


def register_link_protector_handlers(app: Client):
    """Register all link-protector handlers."""

    # ─── /genlink — Generate single-use proxy link ────────────
    @app.on_message(filters.command("genlink") & filters.private)
    async def genlink_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        protect_channels = db.get_channels_by_type("protect")
        if not protect_channels:
            await message.reply_text(
                "<b>❌ No protect channels added yet.</b>\n\n"
                "Use <code>/addch</code> to add a channel first, selecting type <b>Link Protection</b>.",
            )
            return

        # If only one protect channel, generate directly
        if len(protect_channels) == 1:
            await _generate_normal_link(client, message, protect_channels[0]["chat_id"])
            return

        # Multiple channels — ask which one
        buttons = []
        for ch in protect_channels:
            buttons.append([InlineKeyboardButton(
                ch["chat_title"],
                callback_data=f"genlink_{ch['chat_id']}",
            )])

        await message.reply_text(
            "<b>Select a channel to generate a single-use proxy link:</b>",
            reply_markup=InlineKeyboardMarkup(buttons),
        )

    # ─── /reqlink — Generate request-mode proxy link ──────────
    @app.on_message(filters.command("reqlink") & filters.private)
    async def reqlink_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        protect_channels = db.get_channels_by_type("protect")
        if not protect_channels:
            await message.reply_text(
                "<b>❌ No protect channels added yet.</b>\n\n"
                "Use <code>/addch</code> to add a channel first.",
            )
            return

        # If only one protect channel, generate directly
        if len(protect_channels) == 1:
            await _generate_request_link(client, message, protect_channels[0]["chat_id"])
            return

        # Multiple channels — ask which one
        buttons = []
        for ch in protect_channels:
            buttons.append([InlineKeyboardButton(
                ch["chat_title"],
                callback_data=f"reqlink_{ch['chat_id']}",
            )])

        await message.reply_text(
            "<b>Select a channel to generate a request-mode proxy link:</b>",
            reply_markup=InlineKeyboardMarkup(buttons),
        )

    # ─── /bulklink — Generate multiple proxy links ────────────
    @app.on_message(filters.command("bulklink") & filters.private)
    async def bulklink_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        protect_channels = db.get_channels_by_type("protect")
        if not protect_channels:
            await message.reply_text("<b>❌ No protect channels added yet.</b>")
            return

        if len(message.command) < 2:
            await message.reply_text(
                "<b>Usage:</b> <code>/bulklink 5</code>\n\n"
                "Generate multiple proxy links at once. Specify the count.",
            )
            return

        try:
            count = int(message.command[1])
            if count < 1 or count > 50:
                raise ValueError
        except ValueError:
            await message.reply_text("<b>❌ Count must be between 1 and 50.</b>")
            return

        # If multiple protect channels, pick the first one (or let user choose via callback)
        if len(protect_channels) == 1:
            chat_id = protect_channels[0]["chat_id"]
            await _generate_bulk_links(client, message, chat_id, count)
        else:
            buttons = []
            for ch in protect_channels:
                buttons.append([InlineKeyboardButton(
                    ch["chat_title"],
                    callback_data=f"bulklink_{ch['chat_id']}_{count}",
                )])
            await message.reply_text(
                "<b>Select a channel:</b>",
                reply_markup=InlineKeyboardMarkup(buttons),
            )

    # ─── /approveone — Enable auto-approve ────────────────────
    @app.on_message(filters.command("approveone") & filters.private)
    async def approveone_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        protect_channels = db.get_channels_by_type("protect")
        if not protect_channels:
            await message.reply_text("<b>❌ No protect channels found.</b>")
            return

        if len(protect_channels) == 1:
            db.set_approve_mode(protect_channels[0]["chat_id"], True)
            await message.reply_text(
                f"<b>✅ Auto-approve enabled for <code>{protect_channels[0]['chat_title']}</code></b>"
            )
            return

        buttons = []
        for ch in protect_channels:
            buttons.append([InlineKeyboardButton(
                ch["chat_title"],
                callback_data=f"approveon_{ch['chat_id']}",
            )])
        await message.reply_text(
            "<b>Select a channel to enable auto-approve:</b>",
            reply_markup=InlineKeyboardMarkup(buttons),
        )

    # ─── /approveoff — Disable auto-approve ───────────────────
    @app.on_message(filters.command("approveoff") & filters.private)
    async def approveoff_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        protect_channels = db.get_channels_by_type("protect")
        if not protect_channels:
            await message.reply_text("<b>❌ No protect channels found.</b>")
            return

        if len(protect_channels) == 1:
            db.set_approve_mode(protect_channels[0]["chat_id"], False)
            await message.reply_text(
                f"<b>✅ Auto-approve disabled for <code>{protect_channels[0]['chat_title']}</code></b>"
            )
            return

        buttons = []
        for ch in protect_channels:
            buttons.append([InlineKeyboardButton(
                ch["chat_title"],
                callback_data=f"approveoff_{ch['chat_id']}",
            )])
        await message.reply_text(
            "<b>Select a channel to disable auto-approve:</b>",
            reply_markup=InlineKeyboardMarkup(buttons),
        )

    # ─── /reqtime — Set expiry time for proxy links ───────────
    @app.on_message(filters.command("reqtime") & filters.private)
    async def reqtime_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        if len(message.command) < 2:
            await message.reply_text(
                "<b>Usage:</b> <code>/reqtime 60</code>\n\n"
                "Set the default expiry time (in minutes) for newly generated proxy links.\n"
                "Use <code>/reqtime 0</code> for no expiry.",
            )
            return

        minutes = parse_minutes(message.command[1])
        if minutes is None:
            await message.reply_text("<b>❌ Invalid time format.</b>")
            return

        ADMIN_EXPIRY_SETTINGS[message.from_user.id] = minutes

        if minutes == 0:
            await message.reply_text("<b>✅ Proxy links will not expire by default.</b>")
        else:
            await message.reply_text(
                f"<b>✅ New proxy links will expire after {minutes} minute(s).</b>"
            )

    # ─── Join Request Handler (Auto-Approve) ──────────────────
    @app.on_chat_join_request(filters.group | filters.channel)
    async def join_request_handler(client: Client, join_request):
        """
        Fired when a user sends a Join Request to a channel/group.
        If that channel is in 'protect' mode with approve_mode=1,
        auto-approve the request.
        """
        chat_id = join_request.chat.id
        user_id = join_request.from_user.id

        channel = db.get_channel(chat_id)
        if not channel:
            return

        if channel["chat_type"] != "protect":
            return

        if channel.get("approve_mode"):
            try:
                await client.approve_chat_join_request(chat_id, user_id)
                logger.info("Auto-approved join request: user=%s chat=%s", user_id, chat_id)
            except Exception as e:
                logger.error("Failed to auto-approve user %s in chat %s: %s", user_id, chat_id, e)


# ─── Internal: Generate a normal (single-use) proxy link ─────────

async def _generate_normal_link(client: Client, message, chat_id: int):
    """Create a protect_links entry with link_type='normal' and reply with the proxy URL."""
    link_id = generate_link_id()
    expiry_minutes = ADMIN_EXPIRY_SETTINGS.get(message.from_user.id, DEFAULT_LINK_EXPIRY_MINUTES)
    expires_at = time.time() + (expiry_minutes * 60) if expiry_minutes > 0 else None

    db.add_protect_link(
        link_id=link_id,
        chat_id=chat_id,
        link_type="normal",
        created_by=message.from_user.id,
        expires_at=expires_at,
    )

    username = (await client.get_me()).username
    proxy_link = f"https://t.me/{username}?start={link_id}"

    reply_text = f"<b>🔒 Single-Use Proxy Link Generated!</b>\n\n"
    reply_text += f"<b>🔗 Proxy Link:</b> <code>{proxy_link}</code>\n"
    reply_text += f"<b>📝 Type:</b> Normal (single-use invite)\n"
    if expires_at:
        reply_text += f"<b>⏳ Expires in:</b> {expiry_minutes} minute(s)\n"
    else:
        reply_text += f"<b>⏳ Expiry:</b> None (until used)\n"
    reply_text += f"\n<b>⚠️ This link will generate a single-use invite when clicked.</b>"

    buttons = InlineKeyboardMarkup([
        [InlineKeyboardButton("📋 Open Link", url=proxy_link)],
    ])

    await message.reply_text(reply_text, reply_markup=buttons, disable_web_page_preview=True)


# ─── Internal: Generate a request-mode proxy link ────────────────

async def _generate_request_link(client: Client, message, chat_id: int):
    """Create a protect_links entry with link_type='request' and reply with the proxy URL."""
    link_id = generate_link_id()
    expiry_minutes = ADMIN_EXPIRY_SETTINGS.get(message.from_user.id, DEFAULT_LINK_EXPIRY_MINUTES)
    expires_at = time.time() + (expiry_minutes * 60) if expiry_minutes > 0 else None

    db.add_protect_link(
        link_id=link_id,
        chat_id=chat_id,
        link_type="request",
        created_by=message.from_user.id,
        expires_at=expires_at,
    )

    username = (await client.get_me()).username
    proxy_link = f"https://t.me/{username}?start={link_id}"

    reply_text = f"<b>🔒 Request-Mode Proxy Link Generated!</b>\n\n"
    reply_text += f"<b>🔗 Proxy Link:</b> <code>{proxy_link}</code>\n"
    reply_text += f"<b>📝 Type:</b> Request (user must send join request)\n"
    if expires_at:
        reply_text += f"<b>⏳ Expires in:</b> {expiry_minutes} minute(s)\n"
    else:
        reply_text += f"<b>⏳ Expiry:</b> None\n"

    buttons = InlineKeyboardMarkup([
        [InlineKeyboardButton("📋 Open Link", url=proxy_link)],
    ])

    await message.reply_text(reply_text, reply_markup=buttons, disable_web_page_preview=True)


# ─── Internal: Generate bulk proxy links ─────────────────────────

async def _generate_bulk_links(client: Client, message, chat_id: int, count: int):
    """Generate multiple normal proxy links at once."""
    username = (await client.get_me()).username
    expiry_minutes = ADMIN_EXPIRY_SETTINGS.get(message.from_user.id, DEFAULT_LINK_EXPIRY_MINUTES)

    links_text = f"<b>🔒 {count} Proxy Links Generated!</b>\n\n"

    for i in range(count):
        link_id = generate_link_id()
        expires_at = time.time() + (expiry_minutes * 60) if expiry_minutes > 0 else None

        db.add_protect_link(
            link_id=link_id,
            chat_id=chat_id,
            link_type="normal",
            created_by=message.from_user.id,
            expires_at=expires_at,
        )

        proxy_link = f"https://t.me/{username}?start={link_id}"
        links_text += f"<b>{i+1}.</b> <code>{proxy_link}</code>\n"

    if expiry_minutes > 0:
        links_text += f"\n<b>⏳ Each link expires in {expiry_minutes} minute(s).</b>"

    # Split into multiple messages if too long
    if len(links_text) > 4096:
        # Send in chunks
        lines = links_text.split("\n")
        chunk = f"<b>🔒 {count} Proxy Links Generated!</b>\n\n"
        for line in lines[2:]:  # Skip the first two lines (header)
            if len(chunk) + len(line) > 4000:
                await message.reply_text(chunk, disable_web_page_preview=True)
                chunk = ""
            chunk += line + "\n"
        if chunk:
            await message.reply_text(chunk, disable_web_page_preview=True)
    else:
        await message.reply_text(links_text, disable_web_page_preview=True)
