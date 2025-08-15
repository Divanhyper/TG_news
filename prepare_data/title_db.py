"""Simple SQLite helper to store/check hashed article titles.

This module is intentionally small and has no external dependencies.
"""
from __future__ import annotations

import datetime
import os
import sqlite3
from typing import Optional


def _ensure_dir(db_path: str) -> None:
    d = os.path.dirname(db_path)
    if d:
        os.makedirs(d, exist_ok=True)


def init_db(db_path: str) -> None:
    """Create DB file and table if missing."""
    _ensure_dir(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        # Create target table with only hash. If an older schema exists, migrate hashes.
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS seen_titles (
                hash TEXT PRIMARY KEY
            )
            """
        )
        # Check schema; if original table had extra columns, try to migrate existing hashes
        cur.execute("PRAGMA table_info('seen_titles')")
        cols = [r[1] for r in cur.fetchall()]
        if cols != ["hash"]:
            # Attempt migration: create temporary table, copy hashes, replace
            cur.execute("CREATE TABLE IF NOT EXISTS seen_titles_new (hash TEXT PRIMARY KEY)")
            # If old table has hash column, copy values
            try:
                cur.execute("INSERT OR IGNORE INTO seen_titles_new(hash) SELECT hash FROM seen_titles")
            except Exception:
                # If select fails (unexpected schema), ignore
                pass
            cur.execute("DROP TABLE IF EXISTS seen_titles")
            cur.execute("ALTER TABLE seen_titles_new RENAME TO seen_titles")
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


def add(db_path: str, hash_value: str) -> None:
    """Insert a hash into the seen_titles table. Idempotent."""
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute("INSERT OR IGNORE INTO seen_titles (hash) VALUES (?)", (hash_value,))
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
