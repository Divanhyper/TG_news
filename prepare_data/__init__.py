"""prepare_data package exports used by the project root.

Expose: fetch_top_stories, simplify_items, process_top_stories, title_db, ingest_top_stories
"""
from .getdata import fetch_top_stories, simplify_items, process_top_stories, ingest_top_stories
from . import title_db

__all__ = [
    "fetch_top_stories",
    "simplify_items",
    "process_top_stories",
    "title_db",
    "digest_top_stories" if False else "ingest_top_stories",
]
