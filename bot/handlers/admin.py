"""
VJ-LinkProtector Bot — Admin Handler
Handles:
  • /status     — Bot stats (users, files, links)
  • /addadmin   — Add a new admin (owner only)
  • /deladmin   — Remove an admin (owner only)
  • /admins     — List all admins
  • /addch      — Add a channel (FSub or Protect)
  • /delch      — Remove a channel
  • /channels   — List all channels and their types
  • /broadcast  — Send message to all users (owner only)
"""
import asyncio
import logging

from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from bot import database as db, OWNER_ID, CONVO_STATE
from bot.utils import parse_minutes

logger = logging.getLogger(__name__)


def register_admin_handlers(app: Client):
    """Register all admin-related handlers."""

    # ─── /status — Bot Statistics ─────────────────────────────
    @app.on_message(filters.command("status") & filters.private)
    async def status_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        total_users = db.total_users()
        total_files = db.total_files()
        total_links = db.total_protect_links()
        channels = db.get_all_channels()
        fsub_count = len([c for c in channels if c["chat_type"] == "fsub"])
        protect_count = len([c for c in channels if c["chat_type"] == "protect"])
        admins = db.get_all_admins()

        text = (
            "<b>📊 Bot Statistics</b>\n\n"
            f"<b>👥 Total Users:</b> {total_users}\n"
            f"<b>📂 Total Files:</b> {total_files}\n"
            f"<b>🔒 Total Proxy Links:</b> {total_links}\n"
            f"<b>📡 FSub Channels:</b> {fsub_count}\n"
            f"<b>🛡️ Protect Channels:</b> {protect_count}\n"
            f"<b>👨‍💼 Admins:</b> {len(admins)}\n"
        )

        await message.reply_text(text)

    # ─── /addadmin — Add admin (owner only) ───────────────────
    @app.on_message(filters.command("addadmin") & filters.private)
    async def addadmin_command(client: Client, message):
        if not db.is_owner(message.from_user.id):
            await message.reply_text("<b>❌ Owner only command.</b>")
            return

        if len(message.command) < 2:
            await message.reply_text(
                "<b>Usage:</b> <code>/addadmin USER_ID</code>\n\n"
                "Forward a message from the user or provide their Telegram ID.",
            )
            return

        try:
            user_id = int(message.command[1])
        except ValueError:
            await message.reply_text("<b>❌ Invalid user ID. Must be a number.</b>")
            return

        if db.is_admin(user_id):
            await message.reply_text("<b>⚠️ This user is already an admin.</b>")
            return

        db.add_admin(user_id)

        # Try to get the user's name
        try:
            user = await client.get_users(user_id)
            name = user.mention if user else f"<code>{user_id}</code>"
        except Exception:
            name = f"<code>{user_id}</code>"

        await message.reply_text(f"<b>✅ {name} has been added as an admin.</b>")

    # ─── /deladmin — Remove admin (owner only) ────────────────
    @app.on_message(filters.command("deladmin") & filters.private)
    async def deladmin_command(client: Client, message):
        if not db.is_owner(message.from_user.id):
            await message.reply_text("<b>❌ Owner only command.</b>")
            return

        if len(message.command) < 2:
            await message.reply_text("<b>Usage:</b> <code>/deladmin USER_ID</code></b>")
            return

        try:
            user_id = int(message.command[1])
        except ValueError:
            await message.reply_text("<b>❌ Invalid user ID.</b>")
            return

        if user_id == OWNER_ID:
            await message.reply_text("<b>❌ Cannot remove the owner.</b>")
            return

        if db.remove_admin(user_id):
            await message.reply_text(f"<b>✅ Admin <code>{user_id}</code> removed.</b>")
        else:
            await message.reply_text("<b>❌ User is not an admin or is the owner.</b>")

    # ─── /admins — List all admins ────────────────────────────
    @app.on_message(filters.command("admins") & filters.private)
    async def admins_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        admins = db.get_all_admins()
        if not admins:
            await message.reply_text("<b>No admins found.</b>")
            return

        text = "<b>👨‍💼 Admin List</b>\n\n"
        for admin in admins:
            try:
                user = await client.get_users(admin["user_id"])
                name = user.mention
            except Exception:
                name = f"<code>{admin['user_id']}</code>"

            role = "👑 Owner" if admin["is_owner"] else "🔧 Admin"
            text += f"{role}: {name}\n"

        await message.reply_text(text)

    # ─── /addch — Add channel ─────────────────────────────────
    @app.on_message(filters.command("addch") & filters.private)
    async def addch_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        # Ask for the channel
        ask = await message.reply_text(
            "<b>📡 Add Channel</b>\n\n"
            "Forward a message from the channel you want to add, or send the channel ID.\n\n"
            "Then I'll ask you whether it's for Force Sub or Link Protection.",
        )

        CONVO_STATE[message.from_user.id] = "addch_wait_channel"

    # ─── Handle addch conversation flow ───────────────────────
    @app.on_message(filters.private & filters.incoming & ~filters.command(
        ["start", "batch", "link", "genlink", "reqlink", "bulklink",
         "addch", "delch", "channels", "status", "admins", "addadmin",
         "deladmin", "broadcast", "autodel", "delall", "approveone",
         "approveoff", "reqtime", "cancel", "done"]
    ))
    async def addch_conversation(client: Client, message):
        state = CONVO_STATE.get(message.from_user.id)
        if not state:
            return

        # ── Waiting for channel input ──────────────────────────
        if state == "addch_wait_channel":
            chat_id = None
            chat_title = None

            # Try to extract from forwarded message
            if message.forward_from_chat:
                chat_id = message.forward_from_chat.id
                chat_title = message.forward_from_chat.title
            elif message.text:
                # Try to parse channel ID or username
                text = message.text.strip()
                try:
                    chat_id = int(text)
                    chat = await client.get_chat(chat_id)
                    chat_title = chat.title
                except ValueError:
                    # Might be a username like @channel
                    try:
                        chat = await client.get_chat(text)
                        chat_id = chat.id
                        chat_title = chat.title
                    except Exception:
                        await message.reply_text(
                            "<b>❌ Invalid channel. Forward a message from the channel or send its ID/username.</b>"
                        )
                        return
                except Exception:
                    await message.reply_text(
                        "<b>❌ Could not find that channel. Make sure the bot is in the channel.</b>"
                    )
                    return
            else:
                await message.reply_text("<b>❌ Please forward a message from the channel or send its ID.</b>")
                return

            if not chat_id:
                await message.reply_text("<b>❌ Could not identify the channel.</b>")
                CONVO_STATE.pop(message.from_user.id, None)
                return

            # Store the channel info temporarily and ask for type
            CONVO_STATE[message.from_user.id] = {
                "state": "addch_wait_type",
                "chat_id": chat_id,
                "chat_title": chat_title,
            }

            await message.reply_text(
                f"<b>📡 Channel: {chat_title}</b>\n\n"
                "What is this channel for?\n\n"
                "1️⃣ <b>Force Subscription</b> — Users must join before accessing files\n"
                "2️⃣ <b>Link Protection</b> — Generate proxy links for this channel\n\n"
                "Reply with <b>1</b> or <b>2</b>.",
            )

        # ── Waiting for channel type ───────────────────────────
        elif isinstance(state, dict) and state.get("state") == "addch_wait_type":
            text = message.text.strip()
            if text == "1":
                chat_type = "fsub"
                type_name = "Force Subscription"
            elif text == "2":
                chat_type = "protect"
                type_name = "Link Protection"
            else:
                await message.reply_text("<b>❌ Please reply with 1 or 2.</b>")
                return

            chat_id = state["chat_id"]
            chat_title = state["chat_title"]

            db.add_channel(chat_id, chat_title, chat_type)
            CONVO_STATE.pop(message.from_user.id, None)

            await message.reply_text(
                f"<b>✅ Channel Added!</b>\n\n"
                f"<b>📡 Channel:</b> {chat_title}\n"
                f"<b>📝 Type:</b> {type_name}",
            )

    # ─── /delch — Remove channel ──────────────────────────────
    @app.on_message(filters.command("delch") & filters.private)
    async def delch_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        channels = db.get_all_channels()
        if not channels:
            await message.reply_text("<b>❌ No channels added yet.</b>")
            return

        buttons = []
        for ch in channels:
            type_label = "FSub" if ch["chat_type"] == "fsub" else "Protect"
            buttons.append([InlineKeyboardButton(
                f"{ch['chat_title']} ({type_label})",
                callback_data=f"delch_{ch['chat_id']}",
            )])

        await message.reply_text(
            "<b>Select a channel to remove:</b>",
            reply_markup=InlineKeyboardMarkup(buttons),
        )

    # ─── /channels — List all channels ────────────────────────
    @app.on_message(filters.command("channels") & filters.private)
    async def channels_command(client: Client, message):
        if not db.is_admin(message.from_user.id):
            return

        channels = db.get_all_channels()
        if not channels:
            await message.reply_text("<b>❌ No channels added yet. Use /addch to add one.</b>")
            return

        text = "<b>📡 Channel List</b>\n\n"
        for i, ch in enumerate(channels, 1):
            type_label = "🔵 FSub" if ch["chat_type"] == "fsub" else "🛡️ Protect"
            approve = " | Auto-Approve: ✅" if ch.get("approve_mode") else ""
            text += f"<b>{i}.</b> {ch['chat_title']} — {type_label}{approve}\n"

        await message.reply_text(text)

    # ─── /broadcast — Send message to all users ───────────────
    @app.on_message(filters.command("broadcast") & filters.private)
    async def broadcast_command(client: Client, message):
        if not db.is_owner(message.from_user.id):
            await message.reply_text("<b>❌ Owner only command.</b>")
            return

        if len(message.command) < 2:
            CONVO_STATE[message.from_user.id] = "broadcast"
            await message.reply_text(
                "<b>📢 Broadcast Mode</b>\n\n"
                "Send the message you want to broadcast to all users.\n\n"
                "Send <b>/cancel</b> to abort.",
            )
            return

        # Broadcast text provided inline
        broadcast_text = " ".join(message.command[1:])
        await _perform_broadcast(client, message, broadcast_text)

    # ─── Handle broadcast message ─────────────────────────────
    @app.on_message(filters.private & filters.text & ~filters.command(
        ["start", "batch", "link", "genlink", "reqlink", "bulklink",
         "addch", "delch", "channels", "status", "admins", "addadmin",
         "deladmin", "broadcast", "autodel", "delall", "approveone",
         "approveoff", "reqtime", "cancel", "done"]
    ))
    async def broadcast_message_handler(client: Client, message):
        state = CONVO_STATE.get(message.from_user.id)
        if state != "broadcast":
            return

        CONVO_STATE.pop(message.from_user.id, None)
        await _perform_broadcast(client, message, message.text)


# ─── Helper: Perform broadcast ───────────────────────────────────

async def _perform_broadcast(client: Client, message, broadcast_text: str):
    """Send a message to all registered users and report progress."""
    users = db.get_all_users()
    total = len(users)
    sent = 0
    failed = 0
    blocked = 0

    status_msg = await message.reply_text(f"<b>📢 Broadcasting to {total} users...</b>")

    for user_id in users:
        try:
            await client.send_message(user_id, broadcast_text)
            sent += 1
        except Exception as e:
            failed += 1
            err_str = str(e).lower()
            if "blocked" in err_str or "deactivated" in err_str or "user is deactivated" in err_str:
                blocked += 1
                db.delete_user(user_id)

        # Update progress every 50 users
        if (sent + failed) % 50 == 0:
            try:
                await status_msg.edit_text(
                    f"<b>📢 Broadcasting...</b>\n\n"
                    f"✅ Sent: {sent}\n"
                    f"❌ Failed: {failed}\n"
                    f"🚫 Blocked: {blocked}\n"
                    f"📊 Progress: {sent + failed}/{total}"
                )
            except Exception:
                pass

        # Small delay to avoid rate limiting
        await asyncio.sleep(0.05)

    await status_msg.edit_text(
        f"<b>📢 Broadcast Complete!</b>\n\n"
        f"✅ Sent: {sent}\n"
        f"❌ Failed: {failed}\n"
        f"🚫 Blocked & Removed: {blocked}\n"
        f"📊 Total: {total}"
    )
