"""Main entrypoint for the TG_news project.

Provides a small CLI that wraps prepare_data.process_top_stories and writes JSON output.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

from dotenv import load_dotenv  # type: ignore

# import the library functions
from prepare_data import fetch_top_stories, process_top_stories, title_db
from manage_posts.bot import publish_item  # posting example
# NEW imports for new flow
from prepare_data import ingest_top_stories
from manage_posts.bot import publish_from_db


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Fetch NYT Top Stories and output JSON (using prepare_data package)")
    p.add_argument("--section", default="politics", help="Top Stories section (default: politics)")
    p.add_argument("--limit", type=int, default=5, help="Limit number of articles in output")
    p.add_argument("--db", dest="db_path", help="Path to SQLite DB for seen title hashes")
    p.add_argument("--only-new", action="store_true", help="Only include articles not yet in DB (requires --db)")
    p.add_argument("--mark-seen", action="store_true", help="Add returned articles to DB (requires --db)")
    p.add_argument("--raw", action="store_true", help="Output raw NYT API response (bypass simplify/process)")
    # Posting example
    p.add_argument(
        "--post-one",
        action="store_true",
        help="After fetching processed items, publish the first one to Telegram (uses TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID)",
    )
    # New pipeline flags
    p.add_argument("--ingest", action="store_true", help="Fetch stories and store into DB (no output)")
    p.add_argument("--post-from-db", action="store_true", help="Publish posts loaded from DB")
    # DB maintenance flags
    p.add_argument("--reset-db", action="store_true", help="Drop and recreate DB table (clears all data)")
    p.add_argument("--clear-db", action="store_true", help="Delete all rows in DB table but keep schema")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    # load .env if present; override any existing env vars to avoid stale values
    load_dotenv(override=True)

    # Maintenance: reset/clear DB (requires --db)
    if args.reset_db or args.clear_db:
        if not args.db_path:
            print("--reset-db/--clear-db requires --db <path>", file=sys.stderr)
            return 2
        try:
            if args.reset_db:
                title_db.reset_db(args.db_path)
                print(f"DB reset: {args.db_path}", file=sys.stderr)
            elif args.clear_db:
                title_db.clear(args.db_path)
                print(f"DB cleared: {args.db_path}", file=sys.stderr)
        except Exception as e:
            print(f"DB maintenance failed: {e}", file=sys.stderr)
            return 1

    api_key = os.getenv("NYT_API_KEY")
    if not api_key:
        print("Error: NYT API key not provided. Set NYT_API_KEY in environment.", file=sys.stderr)
        return 2

    if args.post_one and args.raw:
        print("--post-one cannot be used together with --raw (needs processed items)", file=sys.stderr)
        return 2

    if args.ingest:
        if not args.db_path:
            print("--ingest requires --db <path>", file=sys.stderr)
            return 2
        try:
            ingest_top_stories(
                api_key=api_key,
                section=args.section,
                limit=args.limit,
                db_path=args.db_path,
            )
            print("Ingestion completed", file=sys.stderr)
        except Exception as e:
            print(f"Ingestion failed: {e}", file=sys.stderr)
            return 1

    if args.post_from_db:
        try:
            publish_from_db(db_path=args.db_path)
        except Exception as e:
            print(f"Post from DB failed: {e}", file=sys.stderr)
            return 1

    # If new pipeline flags were used, exit successfully without old JSON output flow
    if args.ingest or args.post_from_db:
        return 0

    try:
        if args.raw:
            # raw fetch and print
            data = fetch_top_stories(section=args.section, api_key=api_key)
            output: Any = data
        else:
            output = process_top_stories(
                api_key=api_key,
                section=args.section,
                limit=args.limit,
                db_path=args.db_path,
                only_new=bool(args.only_new),
                mark_seen=bool(args.mark_seen),
            )
    except Exception as e:
        print(f"Failed to fetch/process top stories: {e}", file=sys.stderr)
        return 1

    # Optional: publish the first item to Telegram as an example
    if not args.raw and args.post_one:
        try:
            if isinstance(output, list) and output:
                res = publish_item(output[0])
                ok = bool(res.get("ok", True))
                print(f"Posted first item to Telegram: {ok}", file=sys.stderr)
            else:
                print("No items to post.", file=sys.stderr)
        except Exception as e:
            print(f"Failed to post to Telegram: {e}", file=sys.stderr)

    # serialize
    try:
        text = json.dumps(output, ensure_ascii=False, indent=2)
    except Exception:
        text = json.dumps(output)

    # Always print JSON to stdout
    print(text)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
