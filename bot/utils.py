"""
VJ-LinkProtector Bot — Utility Helpers
ID generation, time parsing, FSub membership checker, etc.
"""
import asyncio
import random
import string
import time
from typing import List, Optional

from pyrogram import Client
from pyrogram.errors import UserNotParticipant

from bot import database as db


# ─── Unique ID Generators ────────────────────────────────────────

def generate_file_id(length: int = 6) -> str:
    """Generate a unique file ID like 'File_xY7p2K'."""
    chars = string.ascii_letters + string.digits
    return f"File_{''.join(random.choices(chars, k=length))}"


def generate_link_id(length: int = 6) -> str:
    """Generate a unique protect-link ID like 'Join_aB3x9Q'."""
    chars = string.ascii_letters + string.digits
    return f"Join_{''.join(random.choices(chars, k=length))}"


# ─── Time Parsing ────────────────────────────────────────────────

def parse_minutes(text: str) -> Optional[int]:
    """
    Parse a user-supplied string into minutes.
    Accepts: '30', '30m', '2h', '1d', '1h30m'
    Returns None on failure.
    """
    text = text.strip().lower()
    if text.isdigit():
        return int(text)

    total = 0
    # Hours
    if "h" in text:
        parts = text.split("h")
        if parts[0].strip().isdigit():
            total += int(parts[0].strip()) * 60
        text = parts[1] if len(parts) > 1 else ""
    # Minutes
    if "m" in text:
        parts = text.split("m")
        if parts[0].strip().isdigit():
            total += int(parts[0].strip())
    # Days
    if "d" in text:
        parts = text.split("d")
        if parts[0].strip().isdigit():
            total += int(parts[0].strip()) * 1440

    return total if total > 0 else None


def human_readable_size(size_bytes: int) -> str:
    """Convert bytes to a human-readable string like '12.3 MB'."""
    if size_bytes == 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    size = float(size_bytes)
    while size >= 1024 and i < len(units) - 1:
        size /= 1024
        i += 1
    return f"{size:.1f} {units[i]}"


# ─── Force Subscription Checker ──────────────────────────────────

async def check_fsub(client: Client, user_id: int) -> List[dict]:
    """
    Return a list of FSub channels the user has NOT joined.
    Empty list means the user has joined all required channels.
    """
    fsub_channels = db.get_channels_by_type("fsub")
    not_joined = []

    for ch in fsub_channels:
        try:
            member = await client.get_chat_member(ch["chat_id"], user_id)
            # User is in channel if status is not left/banned
            if member.status.value in ("left", "kicked"):
                not_joined.append(ch)
        except UserNotParticipant:
            not_joined.append(ch)
        except Exception:
            # If the bot can't check (e.g. not admin in channel), skip
            not_joined.append(ch)

    return not_joined


# ─── Auto-Delete Helper ──────────────────────────────────────────

async def auto_delete_message(client: Client, chat_id: int, message_id: int, delay_seconds: int):
    """Sleep for delay_seconds, then delete the message."""
    await asyncio.sleep(delay_seconds)
    try:
        await client.delete_messages(chat_id=chat_id, message_ids=message_id)
    except Exception:
        pass  # Message may already be deleted


# ─── Media Type Detection ────────────────────────────────────────

def get_media_type(message) -> Optional[str]:
    """
    Return the media type string for a Pyrogram message,
    or None if no supported media is attached.
    """
    if message.document:
        return "document"
    if message.video:
        return "video"
    if message.audio:
        return "audio"
    if message.photo:
        return "photo"
    if message.voice:
        return "voice"
    if message.video_note:
        return "video_note"
    if message.text and not message.media:
        return "link"
    return None


def get_file_id(message) -> Optional[str]:
    """Extract the Telegram file_id from a message."""
    for attr in ("document", "video", "audio", "photo", "voice", "video_note"):
        obj = getattr(message, attr, None)
        if obj:
            return obj.file_id
    return None


def get_file_name(message) -> str:
    """Extract a human-readable file name from a message."""
    for attr in ("document", "video", "audio"):
        obj = getattr(message, attr, None)
        if obj and getattr(obj, "file_name", None):
            return obj.file_name
    if message.photo:
        return f"photo_{message.id}.jpg"
    if message.voice:
        return f"voice_{message.id}.ogg"
    if message.video_note:
        return f"video_note_{message.id}.mp4"
    return "Unknown"


def get_file_size(message) -> int:
    """Return the file size in bytes, or 0."""
    for attr in ("document", "video", "audio", "photo", "voice", "video_note"):
        obj = getattr(message, attr, None)
        if obj:
            return getattr(obj, "file_size", 0) or 0
    return 0
