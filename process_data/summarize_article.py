
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig, TextIteratorStreamer
import torch
import threading
from typing import List, Dict, Optional


class ChatModel:
    def __init__(self, model_name: str = "google/gemma-3-4b-it-qat-int4-unquantized", local_files_only: bool = True):
        """
        Initialize the chat model with quantization and safety settings.

        Args:
            model_name: Name/path of the model to load
            local_files_only: Whether to use only local files
        """
        self.tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=local_files_only)

        # Configure 4-bit quantization for efficient inference
        quant_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16
        )

        self.model = AutoModelForCausalLM.from_pretrained(
            model_name,
            local_files_only=local_files_only,
            device_map="auto",
            attn_implementation="sdpa",  # Use efficient attention
            quantization_config=quant_config,
            torch_dtype=torch.bfloat16,
            low_cpu_mem_usage=True
        ).eval()

        # Set pad token if not set
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token

    def generate_response_stream(
            self,
            prompt: str,
            max_new_tokens: int = 1024,
            temperature: float = 0.7,
            top_p: float = 0.9,
            do_sample: bool = True
    ):
        """
        Generate a response to the given prompt with streaming output.

        Args:
            prompt: Input text prompt
            max_new_tokens: Maximum number of tokens to generate
            temperature: Sampling temperature (lower = more deterministic)
            top_p: Nucleus sampling probability threshold
            do_sample: Whether to use sampling

        Yields:
            Generated text chunks in real-time
        """
        # Tokenize input
        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=1024
        ).to(self.model.device)

        # Setup streaming
        streamer = TextIteratorStreamer(
            self.tokenizer, 
            timeout=10.0, 
            skip_prompt=True, 
            skip_special_tokens=True
        )

        # Generation parameters
        generation_kwargs = {
            **inputs,
            "max_new_tokens": max_new_tokens,
            "temperature": temperature,
            "top_p": top_p,
            "do_sample": do_sample,
            "pad_token_id": self.tokenizer.pad_token_id,
            "streamer": streamer
        }

        # Start generation in a separate thread
        thread = threading.Thread(target=self.model.generate, kwargs=generation_kwargs)
        thread.start()

        # Stream the output
        generated_text = ""
        for new_text in streamer:
            generated_text += new_text
            yield new_text

        thread.join()
        return generated_text

    def generate_response(
            self,
            prompt: str,
            max_new_tokens: int = 1024,
            temperature: float = 0.7,
            top_p: float = 0.9,
            do_sample: bool = True
    ) -> str:
        """
        Generate a response to the given prompt.

        Args:
            prompt: Input text prompt
            max_new_tokens: Maximum number of tokens to generate
            temperature: Sampling temperature (lower = more deterministic)
            top_p: Nucleus sampling probability threshold
            do_sample: Whether to use sampling

        Returns:
            Generated response text
        """
        # Tokenize input
        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=1024
        ).to(self.model.device)

        # Generate response
        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                temperature=temperature,
                top_p=top_p,
                do_sample=do_sample,
                pad_token_id=self.tokenizer.pad_token_id
            )

        # Decode and clean up response
        response = self.tokenizer.decode(
            outputs[0][inputs.input_ids.shape[1]:],
            skip_special_tokens=True
        ).strip()

        return response

    def chat_stream(self, sample_html: str):
        """
        Chat with streaming output.
        
        Args:
            conversation: List of messages in format [{"role": "user", "content": "text"}]
        """

        conversation = [
        {
            "role": "system", 
            "content": "Ты - российский журналист и СММ специалист подразделения New York Times. Твоя цель - переводить и адаптировать статьи на русский язык."
        },
        {
            "role": "user", 
            "content": f"""Статья должна быть легко читаемая и состоять из 5-15 предложений.
Можешь добавлять эмодзи для повышения экспрессии и более интересного дизайна.
Статья должна быть на русском языке и нести в себе главные аспекты оригинального текста.

Напиши статью для telegram канала на этот текст:

{sample_html[:2000]}"""  # Ограничиваем длину для быстрого теста
        }
    ]


        prompt = self.tokenizer.apply_chat_template(
            conversation,
            tokenize=False,
            add_generation_prompt=True
        )

        print("Assistant: ", end="", flush=True)
        response = ""
        for chunk in self.generate_response_stream(prompt):
            print(chunk, end="", flush=True)
            response += chunk
        print()  # New line after completion
        return response

    def generate_article(self, conversation: Optional[List[Dict[str, str]]] = None) -> str:
        """
        Generate article content without printing intermediate results.
        
        Args:
            conversation: List of messages in format [{"role": "user", "content": "text"}]
            
        Returns:
            Generated article text
        """
        prompt = self.tokenizer.apply_chat_template(
            conversation,
            tokenize=False,
            add_generation_prompt=True
        )

        # Generate response without printing
        response = self.generate_response(prompt, max_new_tokens=1500, temperature=0.1)
        return response.strip()

    def chat(self, conversation: Optional[List[Dict[str, str]]] = None) -> str:
        prompt = self.tokenizer.apply_chat_template(
                    conversation,
                    tokenize=False,
                    add_generation_prompt=True
                )

        # Generate response
        response = self.generate_response(prompt)
        print(f"Assistant: {response}")


def extract_article_from_html_stream(html_content: str, model: ChatModel = None):
    """
    Extract and transform article content from HTML with streaming output.
    
    Args:
        html_content: Raw HTML content of the article page
        model: Pre-initialized ChatModel instance (optional)
        
    Yields:
        Text chunks as they are generated
    """
    if model is None:
        model = ChatModel()
    
    # Trim input to manageable size
    max_chars = 8000
    html_snippet = html_content[:max_chars]
    
    conversation = [
        {
            "role": "system", 
            "content": "Ты - российский журналист и СММ специалист подразделения New York Times. Твоя цель - переводить и адаптировать статьи на русский язык."
        },
        {
            "role": "user", 
            "content": f"""Статья должна быть легко читаемая и состоять из 5-15 предложений.
Можешь добавлять эмодзи для повышения экспрессии и более интересного дизайна.
Статья должна быть на русском языке и нести в себе главные аспекты оригинального текста.

Напиши статью для telegram канала на этот текст:

{html_snippet}"""
        }
    ]
    
    prompt = model.tokenizer.apply_chat_template(
        conversation,
        tokenize=False,
        add_generation_prompt=True
    )
    
    # Stream the response
    for chunk in model.generate_response_stream(prompt, max_new_tokens=1500, temperature=0.1):
        yield chunk


def extract_article_from_html(html_content: str):
    """
    Legacy wrapper for extract_article_from_html_stream.
    Returns the complete generated content as a dictionary for backward compatibility.
    
    Args:
        html_content: Raw HTML content of the article page
        
    Returns:
        Dict[str, str]: Dictionary with 'content' key containing the complete response
    """
    model = ChatModel()
    content = ""
    for chunk in extract_article_from_html_stream(html_content, model):
        content += chunk
    
    return {"content": content}


if __name__ == "__main__":
    # Example usage
    print("Загружаем модель...")
    chat_model = ChatModel()
    print("Модель загружена!")

    # Читаем тестовый файл
    try:
        sample_html = open("data/content_arco-rubio-birthright-citizenship.txt", "r", encoding="utf-8").read()
    except FileNotFoundError:
        sample_html = "Donald Trump spoke about immigration policies."

    # Создаем диалог


    #print("\n" + "="*50)
    #print("ПОТОКОВЫЙ ВЫВОД (реальное время):")
    #print("="*50)
    
    # Используем потоковый вывод
    response = chat_model.chat_stream(sample_html)

    #print("\n" + "="*50)
    #print("ОБЫЧНЫЙ ВЫВОД (все сразу):")
    #print("="*50)
    
    # Для сравнения - обычный вывод
    #response2 = chat_model.chat(conversation)