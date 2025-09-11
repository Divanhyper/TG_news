# Load model directly
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig

# Настройка квантизации BitsAndBytes в int4
quantization_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_use_double_quant=True,
    bnb_4bit_compute_dtype=torch.float16
)

tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-4B-Thinking-2507")
model = AutoModelForCausalLM.from_pretrained(
    "Qwen/Qwen3-4B-Thinking-2507",
    quantization_config=quantization_config,
    device_map="auto",
    torch_dtype=torch.float16
)

# Отключаем thinking для модели
if hasattr(model.config, 'use_thinking'):
    model.config.use_thinking = False
messages = [
    {"role": "user", "content": "Who are you?"},
]
inputs = tokenizer.apply_chat_template(
	messages,
	add_generation_prompt=True,
	tokenize=True,
	return_dict=True,
	return_tensors="pt",
).to(model.device)

outputs = model.generate(**inputs, max_new_tokens=2000)
print(tokenizer.decode(outputs[0][inputs["input_ids"].shape[-1]:]))

# Функция для создания промпта извлечения статей
def build_messages_for_extraction(html_snippet: str):
    system = (
        "You are an expert HTML content extraction agent. Your task is to extract article content from HTML. "
        "Focus ONLY on text within HTML tags like <p>, <h1>, <h2>, <h3>, <h4>, <h5>, <h6>, <div>, <span>, <article>, <section>. "
        "Ignore all CSS class names as they are obfuscated/encrypted. "
        "Extract the main article title and body text, removing navigation, ads, headers, footers, sidebars, comments, and scripts. "
        "Do NOT think or reason - respond immediately with clean JSON output."
    )

    instructions = (
        "Extract text from HTML tags regardless of class names. "
        "Return only JSON: {\"title\": \"article title\", \"text\": \"main article content\"}. "
        "Combine all paragraph content into readable text separated by double newlines."
    )

    user = (
        "Extract article content from this HTML (ignore obfuscated class names, focus on tag content):\n\n" + html_snippet
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": instructions + "\n\n" + user},
    ]

# Тест извлечения статьи
def test_article_extraction():
    try:
        # Попробуем загрузить HTML файл для тестирования
        with open("output.html", "r", encoding="utf-8") as f:
            html_content = f.read()
        
        # Ограничиваем размер HTML для тестирования
        html_snippet = html_content[:10000]  # Первые 10KB
        
        # Создаем сообщения
        messages = build_messages_for_extraction(html_snippet)
        
        # Применяем шаблон чата
        inputs = tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            tokenize=True,
            return_dict=True,
            return_tensors="pt",
        ).to(model.device)
        
        # Генерируем ответ
        outputs = model.generate(
            **inputs, 
            max_new_tokens=1500,
            temperature=0.1,  # Снижаем температуру для более точного извлечения
            do_sample=False,  # Отключаем сэмплирование для детерминированного вывода
            pad_token_id=tokenizer.eos_token_id,
            eos_token_id=tokenizer.eos_token_id,
            repetition_penalty=1.1
        )
        
        # Декодируем результат
        result = tokenizer.decode(outputs[0][inputs["input_ids"].shape[-1]:], skip_special_tokens=True)
        print("\n" + "="*50)
        print("EXTRACTED ARTICLE:")
        print("="*50)
        print(result)
        
    except FileNotFoundError:
        print("Файл output.html не найден. Создайте файл с HTML контентом для тестирования.")
    except Exception as e:
        print(f"Ошибка при извлечении статьи: {e}")

# Запускаем тест извлечения статьи
test_article_extraction()