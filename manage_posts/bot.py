"""Utilities to publish posts to a Telegram chat/channel via Bot API.

No extra deps required (uses requests). Configure via env vars:
- TELEGRAM_BOT_TOKEN
- TELEGRAM_CHAT_ID

Typical usage from a pipeline:
    from manage_posts.bot import publish_item, publish_items
    publish_items(items)  # items is a list of dicts from process_top_stories
"""
from __future__ import annotations

import html
import os
import time
from typing import Any, Dict, Iterable, Optional

import requests

ENV_TG_TOKEN = "TELEGRAM_BOT_TOKEN"
ENV_TG_CHAT = "TELEGRAM_CHAT_ID"
ENV_DB_PATH = "POSTS_DB_PATH"  # path to SQLite DB with seen_titles


def _get_env(name: str) -> str:
    v = os.getenv(name)
    if not v:
        raise RuntimeError(f"Environment variable {name} is required")
    return v


def _api_url(token: str, method: str) -> str:
    return f"https://api.telegram.org/bot{token}/{method}"


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    # leave space for ellipsis
    return text[: max(0, limit - 1)].rstrip() + "…"


def _build_caption(item: Dict[str, Any]) -> str:
    title = (item.get("title") or "").strip()
    abstract = (item.get("abstract") or "").strip()
    byline = (item.get("byline") or "").strip()
    url = (item.get("url") or "").strip()

    parts = []
    if title:
        parts.append(f"<b>{html.escape(title)}</b>")
    if abstract:
        parts.append(html.escape(abstract))
    if byline:
        parts.append(html.escape(byline))
    if url:
        parts.append(url)
    caption = "\n\n".join(p for p in parts if p)
    return caption


def _get_db_path(explicit: Optional[str] = None) -> str:
    db = explicit or os.getenv(ENV_DB_PATH)
    if not db:
        raise RuntimeError("Database path is required (set POSTS_DB_PATH or pass db_path)")
    return db


def _build_message_from_url(url: str) -> str:
    return f"📰 {url}"


def send_message(
    text: str,
    *,
    token: Optional[str] = None,
    chat_id: Optional[str] = None,
    parse_mode: str = "HTML",
    disable_web_page_preview: bool = False,
    timeout: int = 20,
) -> Dict[str, Any]:
    """Send a text message to Telegram chat/channel.

    Returns Telegram API JSON response (dict). Raises on HTTP errors.
    """
    token = token or _get_env(ENV_TG_TOKEN)
    chat_id = chat_id or _get_env(ENV_TG_CHAT)

    # Telegram limit for sendMessage text is 4096 chars
    data = {
        "chat_id": chat_id,
        "text": _truncate(text, 4096),
        "disable_web_page_preview": bool(disable_web_page_preview),
        "parse_mode": parse_mode,
    }

    resp = requests.post(_api_url(token, "sendMessage"), data=data, timeout=timeout)
    if resp.status_code == 429:
        try:
            retry_after = int(resp.headers.get("Retry-After", "1"))
        except Exception:
            retry_after = 1
        time.sleep(min(max(retry_after, 1), 10))
        resp = requests.post(_api_url(token, "sendMessage"), data=data, timeout=timeout)

    resp.raise_for_status()
    return resp.json()


def send_photo(
    photo_url: str,
    *,
    caption: Optional[str] = None,
    token: Optional[str] = None,
    chat_id: Optional[str] = None,
    parse_mode: str = "HTML",
    timeout: int = 20,
) -> Dict[str, Any]:
    """Send a photo (by URL) with optional caption.

    Note: caption has limit 1024 chars.
    """
    token = token or _get_env(ENV_TG_TOKEN)
    chat_id = chat_id or _get_env(ENV_TG_CHAT)

    data = {
        "chat_id": chat_id,
        "photo": photo_url,
    }
    if caption:
        data["caption"] = _truncate(caption, 1024)
        data["parse_mode"] = parse_mode

    resp = requests.post(_api_url(token, "sendPhoto"), data=data, timeout=timeout)
    if resp.status_code == 429:
        try:
            retry_after = int(resp.headers.get("Retry-After", "1"))
        except Exception:
            retry_after = 1
        time.sleep(min(max(retry_after, 1), 10))
        resp = requests.post(_api_url(token, "sendPhoto"), data=data, timeout=timeout)

    resp.raise_for_status()
    return resp.json()


def publish_item(
    item: Dict[str, Any],
    *,
    token: Optional[str] = None,
    chat_id: Optional[str] = None,
    prefer_photo: bool = True,
) -> Dict[str, Any]:
    """Publish one simplified article dict as a Telegram post.

    If image URL is present and prefer_photo=True, sends photo with caption; otherwise sends text message.
    Returns API response dict.
    """
    caption = _build_caption(item)
    image = (item.get("image") or "").strip() or None

    if image and prefer_photo:
        try:
            return send_photo(image, caption=caption, token=token, chat_id=chat_id)
        except requests.RequestException:
            # fallback to text message if photo failed
            pass

    return send_message(caption, token=token, chat_id=chat_id, disable_web_page_preview=False)


def publish_items(
    items: Iterable[Dict[str, Any]],
    *,
    token: Optional[str] = None,
    chat_id: Optional[str] = None,
    prefer_photo: bool = True,
    sleep_seconds: float = 0.0,
) -> None:
    """Publish multiple items sequentially.

    Prints simple progress logs. Stops on hard HTTP errors.
    """
    for idx, it in enumerate(items, start=1):
        try:
            res = publish_item(it, token=token, chat_id=chat_id, prefer_photo=prefer_photo)
            ok = bool(res.get("ok", True))
            print(f"[{idx}] published: {ok}")
        except Exception as e:
            print(f"[{idx}] failed: {e}")
        if sleep_seconds:
            time.sleep(max(0.0, sleep_seconds))


def publish_from_db(
    *,
    db_path: Optional[str] = None,
    token: Optional[str] = None,
    chat_id: Optional[str] = None,
    prefer_photo: bool = False,
    sleep_seconds: float = 0.0,
) -> None:
    """Load posts from DB and publish to Telegram.

    Currently posts URLs as text messages. Uses POSTS_DB_PATH env if db_path not given.
    """
    from prepare_data import title_db

    db = _get_db_path(db_path)
    urls = title_db.list_urls(db)
    if not urls:
        print("No URLs in DB to post.")
        return

    for idx, url in enumerate(urls, start=1):
        text = _build_message_from_url(url)
        try:
            res = send_message(text, token=token, chat_id=chat_id)
            ok = bool(res.get("ok", True))
            print(f"[{idx}] posted from DB: {ok}")
        except Exception as e:
            print(f"[{idx}] failed from DB: {e}")
        if sleep_seconds:
            time.sleep(max(0.0, sleep_seconds))


__all__ = [
    "send_message",
    "send_photo",
    "publish_item",
    "publish_items",
    "publish_from_db",
]
