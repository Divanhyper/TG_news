#!/usr/bin/env python3
"""
Test script for publish_article function
"""

import os
import sys
from dotenv import load_dotenv
from manage_posts.bot import publish_article

load_dotenv()

def test_publish_article():
    """Test the publish_article function with a sample text."""
    
    # Check if environment variables are set
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    
    if not token:
        print("Error: TELEGRAM_BOT_TOKEN not set")
        return 1
    
    if not chat_id:
        print("Error: TELEGRAM_CHAT_ID not set")
        return 1
    
    # Sample article text
    sample_text = """🗳️ Тестовая статья для Telegram канала

Это тестовое сообщение для проверки функции publish_article. Функция позволяет публиковать обработанные статьи напрямую в Telegram канал.

✅ Основные возможности:
• Отправка текста в Telegram
• Отслеживание в базе данных
• Автоматическая пометка как опубликованной
• Добавление ссылки на оригинал

#тест #новости"""

    test_url = "https://www.nytimes.com/2025/08/23/test-article.html"
    
    # Add source link using the same format as main.py
    from main import format_article_with_source
    formatted_text = format_article_with_source(sample_text, test_url)
    db_path = os.getenv("POSTS_DB_PATH", "articles.db")
    
    print("Testing publish_article function...")
    print(f"Original text length: {len(sample_text)} characters")
    print(f"Formatted text length: {len(formatted_text)} characters")
    print(f"Chat ID: {chat_id}")
    print(f"DB path: {db_path}")
    print("-" * 50)
    print("Formatted text preview:")
    print(formatted_text)
    print("-" * 50)
    
    try:
        result = publish_article(
            text=formatted_text,
            url=test_url,
            db_path=db_path,
            token=token,
            chat_id=chat_id,
            disable_web_page_preview=False  # Enable preview to show the link
        )
        
        print("✅ Publication successful!")
        print(f"Result: {result}")
        return 0
        
    except Exception as e:
        print(f"❌ Publication failed: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(test_publish_article())
