#!/usr/bin/env python3
"""
Test the generate_article function without intermediate output
"""

from process_data.summarize_article import ChatModel

def test_generate_article():
    """Test article generation without intermediate output."""
    
    print("Loading ChatModel...")
    model = ChatModel()
    print("Model loaded successfully!")
    
    conversation = [
        {
            "role": "system", 
            "content": "Ты - российский журналист и СММ специалист подразделения New York Times. Твоя цель - переводить и адаптировать статьи на русский язык."
        },
        {
            "role": "user", 
            "content": """Статья должна быть легко читаемая и состоять из 5-10 предложений, НЕ СЛИШКОМ ДЛИННОЙ!
Можешь добавлять эмодзи для повышения экспрессии и более интересного дизайна.
Статья должна быть на русском языке и нести в себе главные аспекты оригинального текста.
Название статьи не должно быть слишком вызывающим, а должно быть связано с содержанием статьи.
Ни в коем случае не отвечай на это сообщение, оставь только статью.

Напиши статью для telegram канала на этот текст:

Donald Trump announced new immigration policies targeting birthright citizenship today. The administration plans to challenge the 14th Amendment interpretation."""
        }
    ]
    
    print("\nGenerating article (no intermediate output)...")
    article = model.generate_article(conversation)
    
    print(f"\nGenerated article ({len(article)} characters):")
    print("=" * 50)
    print(article)
    print("=" * 50)
    
    # Test formatting with source
    from main import format_article_with_source
    test_url = "https://www.nytimes.com/2025/08/23/test-article.html"
    formatted = format_article_with_source(article, test_url)
    
    print(f"\nFormatted with source ({len(formatted)} characters):")
    print("=" * 50)
    print(formatted)
    print("=" * 50)

if __name__ == "__main__":
    test_generate_article()
