"""
VJ-LinkProtector Bot — Callback Query Handlers
Handles all inline button callback queries from across the bot.
"""
import logging
import time

from pyrogram import Client
from pyrogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from bot import database as db, BOT_USERNAME
from bot.utils import check_fsub

logger = logging.getLogger(__name__)


def register_callback_handlers(app: Client):
    """Register all callback query handlers."""

    @app.on_callback_query()
    async def callback_handler(client: Client, callback: CallbackQuery):
        data = callback.data

        # ─── About ────────────────────────────────────────────
        if data == "about":
            await callback.answer()
            await callback.message.edit_text(
                "<b>🤖 VJ-LinkProtector Bot</b>\n\n"
                "An all-in-one Telegram bot combining <b>File Store</b> and <b>Link Protector</b> features.\n\n"
                "📂 <b>File Store:</b> Save files, generate shareable links, auto-delete, batch processing.\n"
                "🔒 <b>Link Protector:</b> Single-use proxy links, join request auto-approve, expiring links.\n\n"
                "📚 Built with <b>Pyrogram</b> + <b>SQLite</b>",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back", callback_data="back_start")],
                ]),
            )

        # ─── Help ─────────────────────────────────────────────
        elif data == "help":
            await callback.answer()
            help_text = (
                "<b>📖 Command Reference</b>\n\n"
                "<b>📊 General</b>\n"
                "  /start — Start the bot\n"
                "  /status — Bot statistics (admin)\n"
                "  /cancel — Cancel current operation\n\n"
                "<b>📡 Channel Management</b>\n"
                "  /addch — Add a channel (FSub or Protect)\n"
                "  /delch — Remove a channel\n"
                "  /channels — List all channels\n\n"
                "<b>📂 File Store</b>\n"
                "  /link — Generate link for a replied file\n"
                "  /batch — Batch save multiple files\n"
                "  /autodel — Set auto-delete timer\n"
                "  /delall — Delete all files (owner)\n\n"
                "<b>🔒 Link Protector</b>\n"
                "  /genlink — Single-use proxy link\n"
                "  /reqlink — Request-mode proxy link\n"
                "  /bulklink — Generate multiple links\n"
                "  /approveone — Enable auto-approve\n"
                "  /approveoff — Disable auto-approve\n"
                "  /reqtime — Set link expiry time\n\n"
                "<b>👨‍💼 Admin</b>\n"
                "  /addadmin — Add admin (owner)\n"
                "  /deladmin — Remove admin (owner)\n"
                "  /admins — List admins\n"
                "  /broadcast — Message all users (owner)\n"
            )
            await callback.message.edit_text(
                help_text,
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 Back", callback_data="back_start")],
                ]),
            )

        # ─── Back to Start ────────────────────────────────────
        elif data == "back_start":
            await callback.answer()
            await callback.message.edit_text(
                f"<b>Welcome back! Send a file or use a command.</b>",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("About", callback_data="about"),
                     InlineKeyboardButton("Help", callback_data="help")],
                ]),
            )

        # ─── Retry FSub (user clicked "I've Joined") ─────────
        elif data.startswith("retry_"):
            unique_id = data.split("retry_", 1)[1]
            not_joined = await check_fsub(client, callback.from_user.id)

            if not_joined:
                await callback.answer("❌ You still need to join the channel(s)!", show_alert=True)
            else:
                await callback.answer("✅ Verification successful!", show_alert=False)
                # Re-trigger the file delivery by simulating /start File_xxx
                from bot.handlers.user import _handle_file_mode
                # Create a fake message-like object
                await _handle_file_mode(client, callback.message, unique_id)

        # ─── Genlink channel selection ────────────────────────
        elif data.startswith("genlink_"):
            chat_id = int(data.split("genlink_", 1)[1])
            await callback.answer()
            from bot.handlers.link_protector import _generate_normal_link
            await _generate_normal_link(client, callback.message, chat_id)

        # ─── Reqlink channel selection ────────────────────────
        elif data.startswith("reqlink_"):
            chat_id = int(data.split("reqlink_", 1)[1])
            await callback.answer()
            from bot.handlers.link_protector import _generate_request_link
            await _generate_request_link(client, callback.message, chat_id)

        # ─── Bulklink channel selection ───────────────────────
        elif data.startswith("bulklink_"):
            parts = data.split("_")
            chat_id = int(parts[1])
            count = int(parts[2])
            await callback.answer()
            from bot.handlers.link_protector import _generate_bulk_links
            await _generate_bulk_links(client, callback.message, chat_id, count)

        # ─── Approve On channel selection ─────────────────────
        elif data.startswith("approveon_"):
            chat_id = int(data.split("approveon_", 1)[1])
            db.set_approve_mode(chat_id, True)
            channel = db.get_channel(chat_id)
            name = channel["chat_title"] if channel else str(chat_id)
            await callback.answer()
            await callback.message.edit_text(f"<b>✅ Auto-approve enabled for {name}</b>")

        # ─── Approve Off channel selection ────────────────────
        elif data.startswith("approveoff_"):
            chat_id = int(data.split("approveoff_", 1)[1])
            db.set_approve_mode(chat_id, False)
            channel = db.get_channel(chat_id)
            name = channel["chat_title"] if channel else str(chat_id)
            await callback.answer()
            await callback.message.edit_text(f"<b>✅ Auto-approve disabled for {name}</b>")

        # ─── Delete Channel ───────────────────────────────────
        elif data.startswith("delch_"):
            chat_id = int(data.split("delch_", 1)[1])
            channel = db.get_channel(chat_id)
            name = channel["chat_title"] if channel else str(chat_id)
            db.remove_channel(chat_id)
            await callback.answer()
            await callback.message.edit_text(f"<b>🗑️ Channel {name} removed.</b>")

        else:
            await callback.answer("Unknown action.", show_alert=True)
