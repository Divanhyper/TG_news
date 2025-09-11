"""Simple SQLite helper to store/check hashed article titles.

Schema (current):
    seen_titles(
        hash TEXT PRIMARY KEY,
        url TEXT,
        is_published INTEGER NOT NULL DEFAULT 0
    )

Older DBs without ``is_published`` will be migrated in-place on init.

Additionally, we maintain a separate table to track Telegram messages for deletion:
    tg_messages(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id TEXT NOT NULL,
        message_id INTEGER NOT NULL,
        url TEXT,
        created_at INTEGER NOT NULL DEFAULT (strftime('%s','now'))
    )
with a unique index on (chat_id, message_id).
"""
from __future__ import annotations

import os
import sqlite3
from typing import Optional


def _ensure_dir(db_path: str) -> None:
    d = os.path.dirname(db_path)
    if d:
        os.makedirs(d, exist_ok=True)


def _create_fresh(cur: sqlite3.Cursor) -> None:
    cur.execute("DROP TABLE IF EXISTS seen_titles")
    cur.execute(
        """
        CREATE TABLE seen_titles (
            hash TEXT PRIMARY KEY,
            url TEXT,
            is_published INTEGER NOT NULL DEFAULT 0
        )
        """
    )


def init_db(db_path: str) -> None:
    """Ensure DB exists with the target schema. If schema differs, recreate table (clears data)."""
    _ensure_dir(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        # Create if missing
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS seen_titles (
                hash TEXT PRIMARY KEY,
                url TEXT,
                is_published INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        # Verify schema for seen_titles
        cur.execute("PRAGMA table_info('seen_titles')")
        info = cur.fetchall()
        cols = [r[1] for r in info]
        # If table from older version (no is_published) -> migrate by adding column
        if "is_published" not in cols:
            cur.execute("ALTER TABLE seen_titles ADD COLUMN is_published INTEGER NOT NULL DEFAULT 0")
        # If columns are wildly different (corrupt), recreate
        cur.execute("PRAGMA table_info('seen_titles')")
        cols_after = [r[1] for r in cur.fetchall()]
        expected = {"hash", "url", "is_published"}
        if not expected.issubset(set(cols_after)):
            _create_fresh(cur)

        # Ensure auxiliary table for Telegram message tracking exists
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS tg_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL,
                message_id INTEGER NOT NULL,
                url TEXT,
                created_at INTEGER NOT NULL DEFAULT (strftime('%s','now'))
            )
            """
        )
        cur.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_tg_messages_unique
            ON tg_messages(chat_id, message_id)
            """
        )
        conn.commit()
    finally:
        conn.close()


def reset_db(db_path: str) -> None:
    """Force drop and recreate table (full cleanup)."""
    _ensure_dir(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        _create_fresh(cur)
        conn.commit()
    finally:
        conn.close()


def clear(db_path: str) -> None:
    """Delete all rows but keep schema."""
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM seen_titles")
        conn.commit()
    finally:
        conn.close()


# --- Telegram messages tracking helpers ---

def tg_add_message(db_path: str, chat_id: str, message_id: int, url: Optional[str] = None) -> None:
    """Record a Telegram message (for later deletion). Idempotent per (chat_id, message_id)."""
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT OR IGNORE INTO tg_messages (chat_id, message_id, url) VALUES (?, ?, ?)
            """,
            (chat_id, int(message_id), url),
        )
        conn.commit()
    finally:
        conn.close()


def tg_list_messages(db_path: str) -> list[tuple[str, int, Optional[str]]]:
    """Return list of (chat_id, message_id, url) for all tracked messages."""
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT chat_id, message_id, url FROM tg_messages ORDER BY id DESC")
        rows = cur.fetchall()
        out: list[tuple[str, int, Optional[str]]] = []
        for r in rows:
            chat = str(r[0])
            mid = int(r[1])
            url = str(r[2]) if r[2] is not None else None
            out.append((chat, mid, url))
        return out
    finally:
        conn.close()


def tg_remove_message(db_path: str, chat_id: str, message_id: int) -> None:
    """Remove a tracked message (after successful deletion in Telegram)."""
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM tg_messages WHERE chat_id = ? AND message_id = ?", (chat_id, int(message_id)))
        conn.commit()
    finally:
        conn.close()


def tg_clear_messages(db_path: str) -> None:
    """Clear the tg_messages table only."""
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM tg_messages")
        conn.commit()
    finally:
        conn.close()


def exists(db_path: str, hash_value: str) -> bool:
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM seen_titles WHERE hash = ? LIMIT 1", (hash_value,))
        return cur.fetchone() is not None
    finally:
        conn.close()


def add(db_path: str, hash_value: str, url: Optional[str] = None) -> None:
    """Insert a (hash, url) into the seen_titles table. Idempotent by hash."""
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("INSERT OR IGNORE INTO seen_titles (hash, url) VALUES (?, ?)", (hash_value, url))
        conn.commit()
    finally:
        conn.close()


def count(db_path: str) -> int:
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM seen_titles")
        row = cur.fetchone()
        return int(row[0]) if row else 0
    finally:
        conn.close()


def list_all(db_path: str) -> list[tuple[str, Optional[str]]]:
    """Return list of (hash, url) from DB."""
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT hash, url FROM seen_titles")
        rows = cur.fetchall()
        return [(str(r[0]), (str(r[1]) if r[1] is not None else None)) for r in rows]
    finally:
        conn.close()


def list_urls(db_path: str) -> list[str]:
    """Return list of urls from DB (None filtered out)."""
    return [u for _, u in list_all(db_path) if u]


def list_unpublished_urls(db_path: str, *, limit: Optional[int] = None) -> list[str]:
    """Return list of URLs that are not yet published (is_published = 0).

    If limit is provided, returns at most that many URLs.
    """
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        sql = "SELECT url FROM seen_titles WHERE url IS NOT NULL AND is_published = 0"
        if limit is not None and limit > 0:
            sql += " LIMIT ?"
            cur.execute(sql, (int(limit),))
        else:
            cur.execute(sql)
        rows = cur.fetchall()
        return [str(r[0]) for r in rows if r and r[0] is not None]
    finally:
        conn.close()


def mark_published_by_url(db_path: str, url: str) -> None:
    """Mark a row as published by URL."""
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("UPDATE seen_titles SET is_published = 1 WHERE url = ?", (url,))
        conn.commit()
    finally:
        conn.close()


def mark_published_by_hash(db_path: str, hash_value: str) -> None:
    """Mark a row as published by hash."""
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("UPDATE seen_titles SET is_published = 1 WHERE hash = ?", (hash_value,))
        conn.commit()
    finally:
        conn.close()
