"""Simple SQLite helper to store/check hashed article titles.

Schema: seen_titles(hash TEXT PRIMARY KEY, url TEXT)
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
            url TEXT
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
                url TEXT
            )
            """
        )
        # Verify schema
        cur.execute("PRAGMA table_info('seen_titles')")
        cols = [r[1] for r in cur.fetchall()]
        if cols != ["hash", "url"]:
            # Clear DB and create required columns
            _create_fresh(cur)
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
