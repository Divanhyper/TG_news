"""Main entrypoint for the TG_news project.

Provides a small CLI that wraps prepare_data.process_top_stories and writes JSON output.
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import sys
import time
import torch
from typing import Any

from dotenv import load_dotenv  # type: ignore

# import the library functions
from prepare_data import title_db
# loop-mode imports
from prepare_data import ingest_top_stories
from manage_posts.bot import publish_from_db, delete_all_posts, publish_article
from process_data import get_article, fetch_html, extract_css_at9mc1_evys1bk0_content, save_content_to_txt
from process_data.summarize_article import ChatModel


def format_article_with_source(article_text: str, source_url: str) -> str:
    """
    Format article text with source link for Telegram publication.
    
    Args:
        article_text: The processed article content
        source_url: URL to the original article
        
    Returns:
        Formatted text with source link
    """
    # Clean up the article text (remove extra whitespace)
    clean_article = article_text.strip()
    
    # Add source link with proper HTML formatting for Telegram
    formatted_text = f"{clean_article}\n\n📖 <a href=\"{source_url}\">Читать оригинал на NYT</a>"
    
    return formatted_text


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Fetch NYT Top Stories and output JSON (using prepare_data package)")
    
    # Basic fetch parameters
    p.add_argument("--section", default="politics", help="Top Stories section (default: politics)")
    p.add_argument("--limit", type=int, default=20, help="Limit number of articles in output")
    # DB path is fixed: controlled via POSTS_DB_PATH env or default below
    
    # DB filtering options (combined)
    p.add_argument("--db-filter", choices=["only-new", "mark-seen", "both"], 
                   help="DB filtering: 'only-new' (exclude seen), 'mark-seen' (add to DB), 'both' (exclude seen and add new)")
    
    # Operation mode removed; only loop mode is supported now
    p.add_argument("--loop", action="store_true", help="Run ingestion+publishing loop (default)")
    
    # DB maintenance (combined reset/clear)
    p.add_argument("--db-maintenance", choices=["reset", "clear"],
                   help="DB maintenance: 'reset' (drop/recreate table), 'clear' (delete all rows)")

    # Delete all posts previously sent (tracked via DB)
    p.add_argument("--delete-all-posts", action="store_true", help="Delete all tracked Telegram posts and exit")
    
    # Auto-clear DB on exit
    p.add_argument("--auto-clear-db", action="store_true", help="Automatically clear database on exit")
    
    # Loop interval (used with --mode loop)
    p.add_argument("--interval", type=int, default=60, help="Interval in seconds for loop mode (default: 60)")

    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    # load .env if present; override any existing env vars to avoid stale values
    load_dotenv(override=True)

    # Determine DB path (fixed; no CLI option to change). Use articles.db as canonical default.
    db = os.getenv("POSTS_DB_PATH")

    # Maintenance: reset/clear DB
    if args.db_maintenance:
        try:
            if args.db_maintenance == "reset":
                title_db.reset_db(db)
                print(f"DB reset: {db}", file=sys.stderr)
            elif args.db_maintenance == "clear":
                title_db.clear(db)
                print(f"DB cleared: {db}", file=sys.stderr)
        except Exception as e:
            print(f"DB maintenance failed: {e}", file=sys.stderr)
            return 1
        # After maintenance, exit without starting the loop
        return 0

    # Deletion mode: delete tracked posts and exit
    if getattr(args, "delete_all_posts", False):
        try:
            # Attempt to delete tracked messages; if none tracked, scan-delete last 200 as fallback
            delete_all_posts(db_path=db, sleep_seconds=0.5, scan_count=200)
            return 0
        except Exception as e:
            print(f"Delete-all-posts failed: {e}", file=sys.stderr)
            return 1

    api_key = os.getenv("NYT_API_KEY")
    if not api_key:
        print("Error: NYT API key not provided. Set NYT_API_KEY in environment.", file=sys.stderr)
        return 2

    # Run loop: ingest into DB then publish unpublished posts periodically
    interval = max(15, int(args.interval))
    print(f"Starting loop: every {interval}s -> ingest + publish unpublished (DB: {db})", file=sys.stderr)
    
    # Pre-load the model once outside the loop
    print("Loading ChatModel for article processing...", file=sys.stderr)
    chat_model = None
    
    try:
        while True:
            # Ingest latest stories into DB
            try:
                ingest_top_stories(
                    api_key=api_key,
                    section=args.section,
                    limit=args.limit,
                    db_path=db,
                )
                print("Ingestion completed", file=sys.stderr)
            except Exception as e:
                print(f"Ingestion failed: {e}", file=sys.stderr)

            urls = title_db.list_unpublished_urls(db, limit=20)
            print(urls)
            
            # Load model only when we have URLs to process
            if urls and chat_model is None:
                print("Loading ChatModel...", file=sys.stderr)
                chat_model = ChatModel()
                print("ChatModel loaded successfully", file=sys.stderr)
            
            for url in urls:
                try:
                    print(f"Processing URL: {url}", file=sys.stderr)
                    html = fetch_html(url)

                    content = extract_css_at9mc1_evys1bk0_content(html)
                    article_name = url.split("/")[-1].strip(".html")
                    save_content_to_txt(content, f"data/content_{article_name}.txt")
                    
                    # Create conversation format for the chat model
                    conversation = [
                        {
                            "role": "system", 
                            "content": "Ты - российский журналист и СММ специалист подразделения New York Times. Твоя цель - переводить и адаптировать статьи на русский язык."
                        },
                        {
                            "role": "user", 
                            "content": f"""Статья должна быть легко читаемая и состоять из 5-10 предложений, НЕ СЛИШКОМ ДЛИННОЙ!
Можешь добавлять эмодзи для повышения экспрессии и более интересного дизайна.
Статья должна быть на русском языке и нести в себе главные аспекты оригинального текста.
Название статьи не должно быть слишком вызывающим, а должно быть связано с содержанием статьи.
Ни в коем случае не отвечай на это сообщение, оставь только статью.

Напиши статью для telegram канала на этот текст:

{open(f"data/content_{article_name}.txt", "r", encoding="utf-8").read()}"""
                        }
                    ]
                    
                    processed_article_content = chat_model.generate_article(conversation)
                    
                    # Log the result for debugging (but don't print to avoid unwanted output)
                    print(f"Generated article for {url}: {len(processed_article_content)} characters", file=sys.stderr)
                    
                    # Add source link to the processed article
                    article_with_source = format_article_with_source(processed_article_content, url)
                    
                    # Publish the processed article to Telegram
                    try:
                        publish_article(
                            text=article_with_source,
                            url=url,
                            db_path=db,
                            disable_web_page_preview=False  # Enable preview for the source link
                        )
                        print(f"Published to Telegram and marked as published: {url}", file=sys.stderr)
                    except Exception as e:
                        print(f"Failed to publish to Telegram: {e}", file=sys.stderr)
                        # Still mark as published in DB even if Telegram publish failed
                        title_db.mark_published_by_url(db, url)
                        print(f"Marked as published in DB only: {url}", file=sys.stderr)
                    
                except Exception as e:
                    print(f"Failed to process URL {url}: {e}", file=sys.stderr)
                    continue
                
            # Publish any unpublished posts from DB (space out to avoid hitting rate limits)
            try:
                
                pass
                # publish_from_db(db_path=db, limit=args.limit, sleep_seconds=1.0)
            except Exception as e:
                print(f"Publish from DB failed: {e}", file=sys.stderr)

            # Clear GPU memory after processing articles
            if chat_model is not None:
                print("Clearing GPU memory...", file=sys.stderr)
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                gc.collect()
                print("Memory cleared", file=sys.stderr)

            time.sleep(interval)
    except KeyboardInterrupt:
        print("Loop stopped by user.", file=sys.stderr)
        # Clean up model resources
        if chat_model is not None:
            print("Cleaning up model resources...", file=sys.stderr)
            del chat_model
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            gc.collect()
        
        # Auto-clear database if requested
        if args.auto_clear_db:
            try:
                print("Auto-clearing database...", file=sys.stderr)
                title_db.clear(db)
                print(f"Database cleared: {db}", file=sys.stderr)
            except Exception as e:
                print(f"Failed to clear database: {e}", file=sys.stderr)
        
        return 0


if __name__ == "__main__":
    #print(get_article.get_unpublished_article())
    raise SystemExit(main())
