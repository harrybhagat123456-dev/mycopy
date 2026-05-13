"""
VJ-LinkProtector Bot — User Handler (/start)
Implements the critical dual-mode entry point:
  /start          → Welcome message
  /start File_xY7 → VJ Mode: FSub check → send file
  /start Join_xY7 → Protector Mode: single-use / request link
"""
import asyncio
import logging
import time

from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery

from bot import database as db, BOT_USERNAME
from bot.utils import check_fsub, auto_delete_message

logger = logging.getLogger(__name__)

# ─── Welcome Text ────────────────────────────────────────────────

WELCOME_TEXT = """<b>Welcome to {{bot_name}}!</b>

I am an all-in-one bot combining <b>File Store</b> and <b>Link Protector</b> features.

📂 <b>File Store:</b> Save files/links and generate shareable URLs.
🔒 <b>Link Protector:</b> Generate single-use, expiring proxy links for private channels.

<b>Send me a file</b> (if you're an admin) to save it, or use the commands below.</b>"""

FSUB_MISSING_TEXT = """<b>You must join the following channel(s) before accessing files:</b>"""

FSUB_BUTTON_TEXT = "Join Channel"

PROTECTOR_EXPIRED_TEXT = """<b>❌ This link has expired or already been used.</b>

Please request a new link from the admin."""

PROTECTOR_NORMAL_TEXT = """<b>✅ Here is your single-use invite link!</b>

Click the button below to join the channel. This link can only be used <b>once</b> and will expire after use."""

PROTECTOR_REQUEST_TEXT = """<b>✅ Click below to send a Join Request!</b>

Your request will be reviewed (or auto-approved) by the admin."""


# ─── /start Command ──────────────────────────────────────────────

def register_user_handlers(app: Client):
    """Register all user-facing handlers on the Pyrogram client."""

    @app.on_message(filters.command("start") & filters.private)
    async def start_handler(client: Client, message):
        # Always register the user in our DB
        db.add_user(message.from_user.id)

        # ── No payload → Welcome ──────────────────────────────
        if len(message.command) <= 1:
            text = WELCOME_TEXT.replace("{{bot_name}}", message.from_user.mention)
            await message.reply_text(
                text,
                disable_web_page_preview=True,
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("About", callback_data="about"),
                     InlineKeyboardButton("Help", callback_data="help")],
                ]),
            )
            return

        payload = message.command[1]

        # ── VJ File Store Mode: File_xY7p2 ────────────────────
        if payload.startswith("File_"):
            await _handle_file_mode(client, message, payload)

        # ── Link Protector Mode: Join_aB3x9 ───────────────────
        elif payload.startswith("Join_"):
            await _handle_protector_mode(client, message, payload)

        # ── Unknown payload ────────────────────────────────────
        else:
            await message.reply_text("<b>Invalid or expired link.</b>")


# ─── VJ Mode: File Delivery ──────────────────────────────────────

async def _handle_file_mode(client: Client, message, unique_id: str):
    """
    1) Look up the file in the DB.
    2) Check Force Subscription.
    3) If not joined → show join buttons.
    4) If joined → send the file, optionally auto-delete.
    """
    file_record = db.get_file(unique_id)
    if not file_record:
        await message.reply_text("<b>❌ File not found. It may have been removed.</b>")
        return

    # Check FSub
    not_joined = await check_fsub(client, message.from_user.id)
    if not_joined:
        buttons = []
        for ch in not_joined:
            try:
                chat = await client.get_chat(ch["chat_id"])
                invite_link = chat.invite_link or await client.export_chat_invite_link(ch["chat_id"])
                buttons.append([InlineKeyboardButton(f"🔗 {ch['chat_title']}", url=invite_link)])
            except Exception:
                buttons.append([InlineKeyboardButton(f"🔗 {ch['chat_title']}", url=f"https://t.me/c/{ch['chat_id']}")])

        # Add a "Try Again" button
        buttons.append([InlineKeyboardButton("✅ I've Joined — Try Again", callback_data=f"retry_{unique_id}")])

        await message.reply_text(FSUB_MISSING_TEXT, reply_markup=InlineKeyboardMarkup(buttons))
        return

    # Send the file
    media_type = file_record["media_type"]
    file_id = file_record["file_id"]
    caption = file_record["caption"] or ""

    try:
        if media_type == "document":
            sent = await client.send_document(
                message.from_user.id,
                file_id,
                caption=caption,
            )
        elif media_type == "video":
            sent = await client.send_video(
                message.from_user.id,
                file_id,
                caption=caption,
            )
        elif media_type == "audio":
            sent = await client.send_audio(
                message.from_user.id,
                file_id,
                caption=caption,
            )
        elif media_type == "photo":
            sent = await client.send_photo(
                message.from_user.id,
                file_id,
                caption=caption,
            )
        elif media_type == "link":
            sent = await client.send_message(
                message.from_user.id,
                caption or file_record["file_name"],
            )
        else:
            sent = await client.send_document(
                message.from_user.id,
                file_id,
                caption=caption,
            )
    except Exception as e:
        logger.error("Failed to send file %s: %s", unique_id, e)
        await message.reply_text("<b>❌ Failed to send the file. Please try again later.</b>")
        return

    # Auto-delete if configured
    auto_del = file_record["auto_delete_minutes"]
    if auto_del and auto_del > 0:
        await message.reply_text(
            f"<b>⏳ This file will auto-delete in {auto_del} minute(s).</b>"
        )
        asyncio.create_task(
            auto_delete_message(client, message.from_user.id, sent.id, auto_del * 60)
        )


# ─── Protector Mode: Link Delivery ───────────────────────────────

async def _handle_protector_mode(client: Client, message, link_id: str):
    """
    1) Look up the protect link.
    2) Check if used/expired.
    3a) If normal → create single-use invite link, give button, mark used.
    3b) If request → give user a button to the channel to send join request.
    """
    link_record = db.get_protect_link(link_id)

    if not link_record:
        await message.reply_text(PROTECTOR_EXPIRED_TEXT)
        return

    # Check if already used
    if link_record["used"]:
        await message.reply_text(PROTECTOR_EXPIRED_TEXT)
        return

    # Check expiry
    if link_record["expires_at"] and time.time() > link_record["expires_at"]:
        await message.reply_text(PROTECTOR_EXPIRED_TEXT)
        return

    chat_id = link_record["chat_id"]
    link_type = link_record["link_type"]

    if link_type == "normal":
        # Create a single-use invite link via Telegram API
        try:
            invite = await client.create_chat_invite_link(
                chat_id=chat_id,
                member_limit=1,  # Single-use
            )
        except Exception as e:
            logger.error("Failed to create invite link for chat %s: %s", chat_id, e)
            await message.reply_text("<b>❌ Failed to generate invite link. The bot may not have permission.</b>")
            return

        # Mark this proxy link as used
        db.mark_link_used(link_id)

        # Send the invite link button
        await message.reply_text(
            PROTECTOR_NORMAL_TEXT,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🚀 Join Channel", url=invite.invite_link)],
            ]),
        )

    elif link_type == "request":
        # Give user a direct link to the channel so they can send a join request
        try:
            chat = await client.get_chat(chat_id)
            # For private channels, we need an invite link that allows join requests
            invite = await client.create_chat_invite_link(
                chat_id=chat_id,
                creates_join_request=True,
            )
            invite_url = invite.invite_link
        except Exception as e:
            logger.error("Failed to create request link for chat %s: %s", chat_id, e)
            await message.reply_text("<b>❌ Failed to generate join request link.</b>")
            return

        # Don't mark as used yet — the actual join request handler will manage that
        # (We mark used when the join request is approved, to prevent re-use)

        await message.reply_text(
            PROTECTOR_REQUEST_TEXT,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📩 Send Join Request", url=invite_url)],
            ]),
        )

    else:
        await message.reply_text("<b>❌ Unknown link type.</b>")
