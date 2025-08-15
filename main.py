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
from prepare_data import fetch_top_stories, process_top_stories


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Fetch NYT Top Stories and output JSON (using prepare_data package)")
    p.add_argument("--section", default="politics", help="Top Stories section (default: politics)")
    p.add_argument("--limit", type=int, default=5, help="Limit number of articles in output")
    p.add_argument("--db", dest="db_path", help="Path to SQLite DB for seen title hashes")
    p.add_argument("--only-new", action="store_true", help="Only include articles not yet in DB (requires --db)")
    p.add_argument("--mark-seen", action="store_true", help="Add returned articles to DB (requires --db)")
    p.add_argument("--raw", action="store_true", help="Output raw NYT API response (bypass simplify/process)")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    # load .env if present; override any existing env vars to avoid stale values
    load_dotenv(override=True)

    api_key = os.getenv("NYT_API_KEY")
    if not api_key:
        print("Error: NYT API key not provided. Set NYT_API_KEY in environment.", file=sys.stderr)
        return 2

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
