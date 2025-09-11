#!/usr/bin/env python3
"""
Quick test for ChatModel functionality
"""

from process_data.summarize_article import ChatModel

def test_chatmodel():
    print("Loading ChatModel...")
    model = ChatModel()
    print("Model loaded successfully!")
    
    conversation = [
        {
            "role": "system", 
            "content": "Ты - российский журналист. Кратко переведи текст на русский."
        },
        {
            "role": "user", 
            "content": "Donald Trump announced new immigration policies today."
        }
    ]
    
    print("\nTesting chat_stream method:")
    response = model.chat_stream(conversation)
    print(f"\nResponse: {response}")
    
    # Test memory cleanup
    import torch
    import gc
    
    print("\nCleaning up memory...")
    del model
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    gc.collect()
    print("Memory cleanup completed!")

if __name__ == "__main__":
    test_chatmodel()
