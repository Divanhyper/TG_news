#!/usr/bin/env python3
"""
Utility script to check database status
"""

import os
import sys
from dotenv import load_dotenv
from prepare_data import title_db

load_dotenv()

def main():
    db_path = os.getenv("POSTS_DB_PATH", "articles.db")
    
    print(f"Database: {db_path}")
    print("=" * 50)
    
    try:
        # Count total articles
        total_count = title_db.count(db_path)
        print(f"Total articles in DB: {total_count}")
        
        # List all URLs
        all_urls = title_db.list_urls(db_path)
        print(f"All URLs count: {len(all_urls)}")
        
        # List unpublished URLs
        unpublished_urls = title_db.list_unpublished_urls(db_path)
        print(f"Unpublished URLs count: {len(unpublished_urls)}")
        
        print("\nUnpublished URLs:")
        for i, url in enumerate(unpublished_urls[:10], 1):  # Show first 10
            print(f"  {i}. {url}")
        
        if len(unpublished_urls) > 10:
            print(f"  ... and {len(unpublished_urls) - 10} more")
            
        # Show some published URLs
        published_count = len(all_urls) - len(unpublished_urls)
        print(f"\nPublished articles count: {published_count}")
        
    except Exception as e:
        print(f"Error accessing database: {e}")
        return 1
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
