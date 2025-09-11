#!/usr/bin/env python3
"""
Utility to reset all articles to unpublished status
"""

import os
import sys
import sqlite3
from dotenv import load_dotenv

load_dotenv()

def reset_all_to_unpublished():
    db_path = os.getenv("POSTS_DB_PATH", "articles.db")
    
    try:
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        
        # Reset all articles to unpublished
        cur.execute("UPDATE seen_titles SET is_published = 0")
        affected_rows = cur.rowcount
        conn.commit()
        
        print(f"Reset {affected_rows} articles to unpublished status in {db_path}")
        
    except Exception as e:
        print(f"Error: {e}")
        return 1
    finally:
        if 'conn' in locals():
            conn.close()
    
    return 0

if __name__ == "__main__":
    sys.exit(reset_all_to_unpublished())
