"""
VJ-LinkProtector Bot — Database Module (SQLite3)
Creates all tables on startup and exposes CRUD functions used by handlers.
All DB access is synchronous SQLite3 (safe because Pyrogram handlers run
in an asyncio thread pool by default).  For heavy async workloads you
could swap to aiosqlite, but for a single-bot deployment SQLite3 is
more than sufficient.
"""
import sqlite3
import time
from typing import Optional, List, Dict, Any

from bot import DATABASE_NAME

# ─── Connection Helper ────────────────────────────────────────────

def _conn() -> sqlite3.Connection:
    """Return a new connection (SQLite recommends one-per-thread)."""
    con = sqlite3.connect(DATABASE_NAME)
    con.row_factory = sqlite3.Row  # access columns by name
    return con


# ─── Table Creation ───────────────────────────────────────────────

def init_db():
    """Create all tables if they don't already exist."""
    con = _conn()
    cur = con.cursor()

    cur.executescript("""
        CREATE TABLE IF NOT EXISTS channels (
            chat_id        INTEGER PRIMARY KEY,
            chat_title     TEXT,
            chat_type      TEXT,          -- 'fsub' or 'protect'
            approve_mode   INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS files (
            unique_id           TEXT PRIMARY KEY,
            file_id             TEXT,
            file_name           TEXT,
            caption             TEXT,
            media_type          TEXT,      -- 'document','video','audio','link'
            short_link          TEXT,
            created_at          REAL,
            auto_delete_minutes INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS protect_links (
            link_id      TEXT PRIMARY KEY,
            chat_id      INTEGER,
            link_type    TEXT,             -- 'normal' or 'request'
            used         INTEGER DEFAULT 0,
            created_by   INTEGER,
            created_at   REAL,
            expires_at   REAL              -- NULL = no expiry
        );

        CREATE TABLE IF NOT EXISTS admins (
            user_id   INTEGER PRIMARY KEY,
            is_owner  INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS users (
            user_id   INTEGER PRIMARY KEY,
            joined_at REAL
        );
    """)

    # Ensure the owner is always in the admins table
    from bot import OWNER_ID
    cur.execute(
        "INSERT OR IGNORE INTO admins (user_id, is_owner) VALUES (?, 1)",
        (OWNER_ID,),
    )

    con.commit()
    con.close()


# ═══════════════════════════════════════════════════════════════════
#  CHANNELS  (FSub + Protect)
# ═══════════════════════════════════════════════════════════════════

def add_channel(chat_id: int, chat_title: str, chat_type: str) -> bool:
    """Add a channel. chat_type is 'fsub' or 'protect'."""
    con = _conn()
    try:
        con.execute(
            "INSERT OR REPLACE INTO channels (chat_id, chat_title, chat_type, approve_mode) VALUES (?, ?, ?, 0)",
            (chat_id, chat_title, chat_type),
        )
        con.commit()
        return True
    except sqlite3.Error:
        return False
    finally:
        con.close()


def remove_channel(chat_id: int) -> bool:
    con = _conn()
    try:
        cur = con.execute("DELETE FROM channels WHERE chat_id = ?", (chat_id,))
        con.commit()
        return cur.rowcount > 0
    finally:
        con.close()


def get_all_channels() -> List[Dict[str, Any]]:
    con = _conn()
    try:
        rows = con.execute("SELECT * FROM channels").fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def get_channels_by_type(chat_type: str) -> List[Dict[str, Any]]:
    """Return all channels of a given type ('fsub' or 'protect')."""
    con = _conn()
    try:
        rows = con.execute("SELECT * FROM channels WHERE chat_type = ?", (chat_type,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def get_channel(chat_id: int) -> Optional[Dict[str, Any]]:
    con = _conn()
    try:
        row = con.execute("SELECT * FROM channels WHERE chat_id = ?", (chat_id,)).fetchone()
        return dict(row) if row else None
    finally:
        con.close()


def set_approve_mode(chat_id: int, mode: bool) -> bool:
    con = _conn()
    try:
        con.execute("UPDATE channels SET approve_mode = ? WHERE chat_id = ?", (int(mode), chat_id))
        con.commit()
        return True
    finally:
        con.close()


# ═══════════════════════════════════════════════════════════════════
#  FILES  (VJ File Store)
# ═══════════════════════════════════════════════════════════════════

def add_file(unique_id: str, file_id: str, file_name: str,
             caption: str, media_type: str, short_link: str = "",
             auto_delete_minutes: int = 0) -> bool:
    con = _conn()
    try:
        con.execute(
            """INSERT OR REPLACE INTO files
               (unique_id, file_id, file_name, caption, media_type, short_link, created_at, auto_delete_minutes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (unique_id, file_id, file_name, caption, media_type, short_link, time.time(), auto_delete_minutes),
        )
        con.commit()
        return True
    except sqlite3.Error:
        return False
    finally:
        con.close()


def get_file(unique_id: str) -> Optional[Dict[str, Any]]:
    con = _conn()
    try:
        row = con.execute("SELECT * FROM files WHERE unique_id = ?", (unique_id,)).fetchone()
        return dict(row) if row else None
    finally:
        con.close()


def get_all_files() -> List[Dict[str, Any]]:
    con = _conn()
    try:
        rows = con.execute("SELECT * FROM files ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def delete_file(unique_id: str) -> bool:
    con = _conn()
    try:
        cur = con.execute("DELETE FROM files WHERE unique_id = ?", (unique_id,))
        con.commit()
        return cur.rowcount > 0
    finally:
        con.close()


def delete_all_files() -> int:
    con = _conn()
    try:
        cur = con.execute("DELETE FROM files")
        con.commit()
        return cur.rowcount
    finally:
        con.close()


def total_files() -> int:
    con = _conn()
    try:
        return con.execute("SELECT COUNT(*) FROM files").fetchone()[0]
    finally:
        con.close()


def update_file_short_link(unique_id: str, short_link: str):
    con = _conn()
    try:
        con.execute("UPDATE files SET short_link = ? WHERE unique_id = ?", (short_link, unique_id))
        con.commit()
    finally:
        con.close()


# ═══════════════════════════════════════════════════════════════════
#  PROTECT LINKS  (Link Protector)
# ═══════════════════════════════════════════════════════════════════

def add_protect_link(link_id: str, chat_id: int, link_type: str,
                     created_by: int, expires_at: Optional[float] = None) -> bool:
    con = _conn()
    try:
        con.execute(
            """INSERT OR REPLACE INTO protect_links
               (link_id, chat_id, link_type, used, created_by, created_at, expires_at)
               VALUES (?, ?, ?, 0, ?, ?, ?)""",
            (link_id, chat_id, link_type, created_by, time.time(), expires_at),
        )
        con.commit()
        return True
    except sqlite3.Error:
        return False
    finally:
        con.close()


def get_protect_link(link_id: str) -> Optional[Dict[str, Any]]:
    con = _conn()
    try:
        row = con.execute("SELECT * FROM protect_links WHERE link_id = ?", (link_id,)).fetchone()
        return dict(row) if row else None
    finally:
        con.close()


def mark_link_used(link_id: str):
    con = _conn()
    try:
        con.execute("UPDATE protect_links SET used = 1 WHERE link_id = ?", (link_id,))
        con.commit()
    finally:
        con.close()


def get_active_protect_links(chat_id: int) -> List[Dict[str, Any]]:
    """Return all unused, non-expired links for a channel."""
    now = time.time()
    con = _conn()
    try:
        rows = con.execute(
            "SELECT * FROM protect_links WHERE chat_id = ? AND used = 0 AND (expires_at IS NULL OR expires_at > ?)",
            (chat_id, now),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def total_protect_links() -> int:
    con = _conn()
    try:
        return con.execute("SELECT COUNT(*) FROM protect_links").fetchone()[0]
    finally:
        con.close()


def delete_protect_link(link_id: str) -> bool:
    con = _conn()
    try:
        cur = con.execute("DELETE FROM protect_links WHERE link_id = ?", (link_id,))
        con.commit()
        return cur.rowcount > 0
    finally:
        con.close()


# ═══════════════════════════════════════════════════════════════════
#  ADMINS
# ═══════════════════════════════════════════════════════════════════

def add_admin(user_id: int, is_owner: bool = False) -> bool:
    con = _conn()
    try:
        con.execute("INSERT OR IGNORE INTO admins (user_id, is_owner) VALUES (?, ?)", (user_id, int(is_owner)))
        con.commit()
        return True
    finally:
        con.close()


def remove_admin(user_id: int) -> bool:
    con = _conn()
    try:
        cur = con.execute("DELETE FROM admins WHERE user_id = ? AND is_owner = 0", (user_id,))
        con.commit()
        return cur.rowcount > 0
    finally:
        con.close()


def is_admin(user_id: int) -> bool:
    con = _conn()
    try:
        row = con.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,)).fetchone()
        return row is not None
    finally:
        con.close()


def is_owner(user_id: int) -> bool:
    con = _conn()
    try:
        row = con.execute("SELECT 1 FROM admins WHERE user_id = ? AND is_owner = 1", (user_id,)).fetchone()
        return row is not None
    finally:
        con.close()


def get_all_admins() -> List[Dict[str, Any]]:
    con = _conn()
    try:
        rows = con.execute("SELECT * FROM admins").fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


# ═══════════════════════════════════════════════════════════════════
#  USERS
# ═══════════════════════════════════════════════════════════════════

def add_user(user_id: int):
    con = _conn()
    try:
        con.execute("INSERT OR IGNORE INTO users (user_id, joined_at) VALUES (?, ?)", (user_id, time.time()))
        con.commit()
    finally:
        con.close()


def total_users() -> int:
    con = _conn()
    try:
        return con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    finally:
        con.close()


def get_all_users() -> List[int]:
    con = _conn()
    try:
        rows = con.execute("SELECT user_id FROM users").fetchall()
        return [r["user_id"] for r in rows]
    finally:
        con.close()


def delete_user(user_id: int):
    con = _conn()
    try:
        con.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
        con.commit()
    finally:
        con.close()
