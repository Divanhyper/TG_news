# !pip install llama-cpp-python

from llama_cpp import Llama

llm = Llama.from_pretrained(
	repo_id="recursechat/google_gemma-3-4b-it-GGUF",
	filename="google_gemma-3-4b-it-Q6_K_L.gguf",
)
