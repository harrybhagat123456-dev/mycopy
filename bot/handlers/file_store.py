"""
VJ-LinkProtector Bot — File Store Handler
Handles:
  • Auto-saving files/links when an admin sends media in private chat
  • /batch — start batch file saving
  • /autodel — set auto-delete timer for next file
  • /delall — delete all files (owner only)
  • /link — generate a shareable link for a replied-to file
"""
import asyncio
import logging
import re

from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from bot import database as db, BOT_USERNAME, CONVO_STATE, AUTO_DELETE_SET, SHORTNER_API
from bot.utils import (
    generate_file_id,
    get_media_type,
    get_file_id,
    get_file_name,
    get_file_size,
    human_readable_size,
    parse_minutes,
)
from bot.shortner import shorten_url

logger = logging.getLogger(__name__)


def register_file_store_handlers(app: Client):
    """Register all file-store-related handlers."""

    # ─── Auto-Save: Admin sends media in private chat ─────────
    @app.on_message(
        filters.private
        & filters.media
        & ~filters.command(["start", "batch", "link", "genlink", "reqlink", "bulklink"])
        & filters.incoming
    )
    async def auto_save_file(client: Client, message):
        """When an admin sends a file/link to the bot, auto-save and reply with share link."""
        if not db.is_admin(message.from_user.id):
            return

        # If the user is in batch mode, skip (handled separately)
        state = CONVO_STATE.get(message.from_user.id)
        if state == "batch":
            return

        await _save_and_reply(client, message)

    # ─── /link — Generate shareable link for replied message ──
    @app.on_message(filters.command("link") & filters.private)
    async def link_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        replied = message.reply_to_message
        if not replied:
            await message.reply_text("<b>Reply to a file/video/audio to generate a shareable link.</b>")
            return

        if not get_media_type(replied):
            await message.reply_text("<b>Reply to a supported media file.</b>")
            return

        await _save_and_reply(client, replied, reply_to=message)

    # ─── /batch — Start batch file saving ─────────────────────
    @app.on_message(filters.command("batch") & filters.private)
    async def batch_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        CONVO_STATE[message.from_user.id] = "batch"
        await message.reply_text(
            "<b>📦 Batch Mode Activated!</b>\n\n"
            "Forward or send all the files you want to save.\n"
            "Each file will be saved automatically.\n\n"
            "Send <b>/done</b> when finished or <b>/cancel</b> to abort.",
        )

    # ─── /done — Finish batch saving ──────────────────────────
    @app.on_message(filters.command("done") & filters.private)
    async def done_command(client: Client, message):
        state = CONVO_STATE.get(message.from_user.id)
        if state == "batch":
            CONVO_STATE.pop(message.from_user.id, None)
            await message.reply_text("<b>✅ Batch mode ended.</b>")
        elif state == "broadcast":
            CONVO_STATE.pop(message.from_user.id, None)
            await message.reply_text("<b>✅ Broadcast cancelled.</b>")
        else:
            CONVO_STATE.pop(message.from_user.id, None)

    # ─── /cancel — Cancel current conversation ────────────────
    @app.on_message(filters.command("cancel") & filters.private)
    async def cancel_command(client: Client, message):
        state = CONVO_STATE.pop(message.from_user.id, None)
        if state:
            await message.reply_text(f"<b>❌ {state.title()} mode cancelled.</b>")
        else:
            await message.reply_text("<b>Nothing to cancel.</b>")

    # ─── Batch: Save incoming files while in batch mode ────────
    @app.on_message(
        filters.private
        & filters.media
        & filters.incoming
    )
    async def batch_save_file(client: Client, message):
        """Save files while the user is in batch mode."""
        state = CONVO_STATE.get(message.from_user.id)
        if state != "batch":
            return
        if not db.is_admin(message.from_user.id):
            return

        await _save_and_reply(client, message, silent=True)

    # ─── /autodel — Set auto-delete timer ─────────────────────
    @app.on_message(filters.command("autodel") & filters.private)
    async def autodel_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        if len(message.command) < 2:
            await message.reply_text(
                "<b>Usage:</b> <code>/autodel 30</code>\n\n"
                "Set auto-delete timer in minutes for the next file you send.\n"
                "Use <code>/autodel 0</code> to disable.",
            )
            return

        minutes = parse_minutes(message.command[1])
        if minutes is None:
            await message.reply_text("<b>❌ Invalid time format. Use a number in minutes (e.g. 30, 60, 120).</b>")
            return

        AUTO_DELETE_SET[message.from_user.id] = minutes

        if minutes == 0:
            await message.reply_text("<b>✅ Auto-delete disabled for your next file.</b>")
        else:
            await message.reply_text(f"<b>✅ Next file you send will auto-delete in {minutes} minute(s).</b>")

    # ─── /delall — Delete all files (owner only) ──────────────
    @app.on_message(filters.command("delall") & filters.private)
    async def delall_command(client: Client, message):
        if not db.is_owner(message.from_user.id):
            await message.reply_text("<b>❌ Owner only command.</b>")
            return

        count = db.delete_all_files()
        await message.reply_text(f"<b>🗑️ Deleted {count} file(s) from the database.</b>")


# ─── Helper: Save file and reply with link ───────────────────────

async def _save_and_reply(client: Client, message, reply_to=None, silent: bool = False):
    """
    Core function: save a file to the DB, generate share link, optionally shorten.
    """
    media_type = get_media_type(message)
    if not media_type:
        if not silent:
            await message.reply_text("<b>❌ Unsupported media type.</b>")
        return

    file_id = get_file_id(message)
    file_name = get_file_name(message)
    file_size = get_file_size(message)
    caption = message.caption or ""

    # Build custom caption (VJ style)
    custom_caption = f"<b>📂 File:</b> <code>{file_name}</code>\n"
    custom_caption += f"<b>📏 Size:</b> {human_readable_size(file_size)}\n"

    # Generate unique ID
    unique_id = generate_file_id()

    # Get auto-delete setting
    auto_del = AUTO_DELETE_SET.pop(message.from_user.id, 0)

    # Save to database
    db.add_file(
        unique_id=unique_id,
        file_id=file_id,
        file_name=file_name,
        caption=caption or custom_caption,
        media_type=media_type,
        short_link="",
        auto_delete_minutes=auto_del,
    )

    # Build shareable link
    username = (await client.get_me()).username
    share_link = f"https://t.me/{username}?start={unique_id}"

    # Shorten URL if API is configured
    short_link = ""
    if SHORTNER_API:
        short_link = await shorten_url(share_link)
        if short_link:
            db.update_file_short_link(unique_id, short_link)

    # Build reply text
    reply_text = f"<b>✅ File Saved!</b>\n\n"
    reply_text += f"<b>📂 Name:</b> <code>{file_name}</code>\n"
    reply_text += f"<b>📏 Size:</b> {human_readable_size(file_size)}\n"
    reply_text += f"<b>🔗 Share Link:</b> {share_link}\n"
    if short_link:
        reply_text += f"<b>🖇️ Short Link:</b> {short_link}\n"
    if auto_del > 0:
        reply_text += f"<b>⏳ Auto-Delete:</b> {auto_del} minute(s)\n"

    # Inline buttons for quick copy
    buttons = InlineKeyboardMarkup([
        [InlineKeyboardButton("📋 Copy Link", url=share_link)],
    ])

    target = reply_to or message
    await target.reply_text(reply_text, reply_markup=buttons, disable_web_page_preview=True)
