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
        # Respect Retry-After header; cap to a reasonable maximum to avoid very long sleeps
        time.sleep(min(max(retry_after, 1), 60))
        resp = requests.post(_api_url(token, "sendMessage"), data=data, timeout=timeout)

    resp.raise_for_status()
    res_json = resp.json()
    # Auto-track sent message id for later deletion if DB path is available
    try:
        db = os.getenv(ENV_DB_PATH)
        if db:
            from prepare_data import title_db  # local import to avoid cycles
            message = (res_json.get("result") or {})
            mid = int(message.get("message_id"))
            chat_obj = (message.get("chat") or {})
            chat_val = chat_obj.get("id") or chat_id
            chat_str = str(chat_val)
            title_db.tg_add_message(db, chat_str, mid, url=None)
    except Exception:
        pass
    return res_json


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
        # Respect Retry-After header; cap to a reasonable maximum to avoid very long sleeps
        time.sleep(min(max(retry_after, 1), 60))
        resp = requests.post(_api_url(token, "sendPhoto"), data=data, timeout=timeout)

    resp.raise_for_status()
    res_json = resp.json()
    # Auto-track sent photo message id if DB path is available
    try:
        db = os.getenv(ENV_DB_PATH)
        if db:
            from prepare_data import title_db  # local import to avoid cycles
            message = (res_json.get("result") or {})
            mid = int(message.get("message_id"))
            chat_obj = (message.get("chat") or {})
            chat_val = chat_obj.get("id") or chat_id
            chat_str = str(chat_val)
            title_db.tg_add_message(db, chat_str, mid, url=None)
    except Exception:
        pass
    return res_json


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
    limit: Optional[int] = None,
) -> None:
    """Load posts from DB and publish to Telegram.

    Currently posts URLs as text messages. Uses POSTS_DB_PATH env if db_path not given.
    """
    from prepare_data import title_db

    db = _get_db_path(db_path)
    urls = title_db.list_unpublished_urls(db, limit=limit)
    if not urls:
        print("No unpublished URLs in DB to post.")
        return

    for idx, url in enumerate(urls, start=1):
        text = _build_message_from_url(url)
        try:
            res = send_message(text, token=token, chat_id=chat_id)
            ok = bool(res.get("ok", True))
            print(f"[{idx}] posted from DB: {ok}")
            if ok:
                try:
                    title_db.mark_published_by_url(db, url)
                    # Track Telegram message id for potential deletions
                    try:
                        message = (res.get("result") or {})
                        message_id = int(message.get("message_id"))
                        chat = (message.get("chat") or {}).get("id")
                        chat_str = str(chat) if chat is not None else _get_env(ENV_TG_CHAT)
                        title_db.tg_add_message(db, chat_str, message_id, url=url)
                    except Exception:
                        pass
                except Exception as e:
                    print(f"[{idx}] warn: failed to mark published: {e}")
        except Exception as e:
            print(f"[{idx}] failed from DB: {e}")
        if sleep_seconds:
            time.sleep(max(0.0, sleep_seconds))

def publish_article(
    text: str,
    *,
    url: Optional[str] = None,
    db_path: Optional[str] = None,
    token: Optional[str] = None,
    chat_id: Optional[str] = None,
    parse_mode: str = "HTML",
    disable_web_page_preview: bool = True,
    timeout: int = 20,
) -> Dict[str, Any]:
    """Publish a single article text to Telegram.
    
    Args:
        text: The article content to publish
        url: Optional URL to associate with this article (for database tracking)
        db_path: Optional database path for tracking sent messages
        token: Telegram bot token (uses env var if not provided)
        chat_id: Telegram chat/channel ID (uses env var if not provided)
        parse_mode: Telegram parse mode (default: HTML)
        disable_web_page_preview: Whether to disable web page preview
        timeout: Request timeout in seconds
        
    Returns:
        Telegram API response as dict
    """
    try:
        # Send message to Telegram
        res = send_message(
            text, 
            token=token, 
            chat_id=chat_id, 
            parse_mode=parse_mode,
            disable_web_page_preview=disable_web_page_preview,
            timeout=timeout
        )
        
        ok = bool(res.get("ok", True))
        print(f"Article published: {ok}")
        
        # If successful and we have a URL, mark it as published in database
        if ok and url and db_path:
            try:
                from prepare_data import title_db
                title_db.mark_published_by_url(db_path, url)
                print(f"Marked as published in DB: {url}")
                
                # Track Telegram message id for potential deletions
                try:
                    message = (res.get("result") or {})
                    message_id = int(message.get("message_id"))
                    chat = (message.get("chat") or {}).get("id")
                    chat_str = str(chat) if chat is not None else _get_env(ENV_TG_CHAT)
                    title_db.tg_add_message(db_path, chat_str, message_id, url=url)
                    print(f"Message tracked in DB: {message_id}")
                except Exception as e:
                    print(f"Warning: failed to track message in DB: {e}")
                    
            except Exception as e:
                print(f"Warning: failed to mark as published in DB: {e}")
        
        return res
        
    except Exception as e:
        print(f"Failed to publish article: {e}")
        raise


def delete_message(*, token: Optional[str] = None, chat_id: str, message_id: int, timeout: int = 20) -> Dict[str, Any]:
    """Delete a specific message by chat_id and message_id."""
    token = token or _get_env(ENV_TG_TOKEN)
    data = {
        "chat_id": chat_id,
        "message_id": int(message_id),
    }
    resp = requests.post(_api_url(token, "deleteMessage"), data=data, timeout=timeout)
    if resp.status_code == 429:
        try:
            retry_after = int(resp.headers.get("Retry-After", "1"))
        except Exception:
            retry_after = 1
        time.sleep(min(max(retry_after, 1), 60))
        resp = requests.post(_api_url(token, "deleteMessage"), data=data, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def delete_all_posts(*, db_path: Optional[str] = None, token: Optional[str] = None, sleep_seconds: float = 0.0, scan_count: Optional[int] = None) -> None:
    """Delete all previously tracked posts from the chat and remove them from tracking.

    Uses tg_messages table to find (chat_id, message_id). Safe to call repeatedly.
    """
    from prepare_data import title_db

    db = _get_db_path(db_path)
    rows = title_db.tg_list_messages(db)
    if not rows:
        # Fallback: try to scan-delete recent messages if requested
        if scan_count and scan_count > 0:
            print(f"No tracked messages; attempting scan-delete of last {scan_count} messages…")
            deleted, attempted = delete_recent_messages_scan(count=scan_count, token=token, sleep_seconds=sleep_seconds)
            print(f"Scan-delete finished: deleted {deleted}/{attempted} attempts.")
            return
        print("No tracked messages to delete.")
        return
    ok_cnt = 0
    for idx, (chat_id, message_id, url) in enumerate(rows, start=1):
        try:
            res = delete_message(token=token, chat_id=chat_id, message_id=message_id)
            ok = bool(res.get("ok", True))
            print(f"[{idx}] deleted: {ok} (msg_id={message_id})")
            if ok:
                ok_cnt += 1
                try:
                    title_db.tg_remove_message(db, chat_id, message_id)
                except Exception:
                    pass
        except Exception as e:
            print(f"[{idx}] delete failed: {e}")
        if sleep_seconds:
            time.sleep(max(0.0, sleep_seconds))
    print(f"Deleted {ok_cnt}/{len(rows)} tracked messages.")

def delete_recent_messages_scan(
    *,
    count: int = 200,
    token: Optional[str] = None,
    chat_id: Optional[str] = None,
    sleep_seconds: float = 0.0,
) -> tuple[int, int]:
    """Best-effort deletion of the last N messages by scanning message_id backwards.

    Strategy:
      - Determine a starting message_id (from latest tracked or by sending a temporary ping message).
      - Attempt deleteMessage for start_id, start_id-1, ..., start_id-(count-1).
      - Ignore errors and continue.

    Returns: (deleted_count, attempted_count)
    """
    from prepare_data import title_db

    db = os.getenv(ENV_DB_PATH)
    token = token or _get_env(ENV_TG_TOKEN)

    # Try to get a starting point from tracked table
    start_id: Optional[int] = None
    chat_for_delete: Optional[str] = None
    if db:
        rows = title_db.tg_list_messages(db)
        if rows:
            # rows are ordered DESC by id; take the first as latest tracked
            chat_for_delete, latest_id, _ = rows[0]
            start_id = int(latest_id)

    # If not available, send a short ping message to get a current message_id
    ping_tracked = False
    if start_id is None:
        res = send_message("cleanup scan ping", token=token, chat_id=chat_id or os.getenv(ENV_TG_CHAT))
        message = (res.get("result") or {})
        start_id = int(message.get("message_id"))
        chat_obj = (message.get("chat") or {})
        chat_for_delete = str(chat_obj.get("id") or (chat_id or _get_env(ENV_TG_CHAT)))
        ping_tracked = True

    deleted = 0
    attempted = 0
    assert start_id is not None and chat_for_delete is not None
    for i in range(count):
        mid = start_id - i
        if mid <= 0:
            break
        attempted += 1
        try:
            res = delete_message(token=token, chat_id=chat_for_delete, message_id=mid)
            ok = bool(res.get("ok", True))
            if ok:
                deleted += 1
                # If tracked, remove record
                try:
                    if db:
                        title_db.tg_remove_message(db, chat_for_delete, mid)
                except Exception:
                    pass
        except Exception:
            # ignore non-existing/forbidden errors
            pass
        if sleep_seconds:
            time.sleep(max(0.0, sleep_seconds))

    # Remove ping record from tracking if we created one and it still exists in tracking
    if ping_tracked and db:
        try:
            title_db.tg_remove_message(db, chat_for_delete, start_id)
        except Exception:
            pass

    return deleted, attempted

__all__ = [
    "send_message",
    "send_photo",
    "publish_item",
    "publish_items",
    "publish_from_db",
    "delete_message",
    "delete_all_posts",
    "delete_recent_messages_scan",
]
