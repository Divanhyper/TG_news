from transformers import AutoModelForCausalLM, AutoTokenizer
from huggingface_hub import snapshot_download
import traceback

model_name = "Qwen/Qwen3-4B-Thinking-2507"

# try to download snapshot with force_download to avoid corrupted cache
try:
    print(f"Downloading model snapshot for {model_name} with force_download=True...")
    local_dir = snapshot_download(model_name, force_download=True, resume_download=False)
    tokenizer = AutoTokenizer.from_pretrained(local_dir, trust_remote_code=True)
    model = AutoModelForCausalLM.from_pretrained(
        local_dir,
        torch_dtype="auto",
        device_map="auto"
    )
except Exception as e:
    print("Snapshot download failed — falling back to from_pretrained with force_download. Error:", e)
    traceback.print_exc()
    tokenizer = AutoTokenizer.from_pretrained(model_name, force_download=True, trust_remote_code=True)
    model = AutoModelForCausalLM.from_pretrained(
        model_name,
        torch_dtype="auto",
        device_map="auto",
        force_download=True
    )

# prepare the model input
prompt = "Give me a short introduction to large language model."
messages = [
    {"role": "user", "content": prompt}
]
text = tokenizer.apply_chat_template(
    messages,
    tokenize=False,
    add_generation_prompt=True,
)
model_inputs = tokenizer([text], return_tensors="pt").to(model.device)

# conduct text completion
generated_ids = model.generate(
    **model_inputs,
    max_new_tokens=32768
)
output_ids = generated_ids[0][len(model_inputs.input_ids[0]):].tolist() 

# parsing thinking content
try:
    # rindex finding 151668 (</think>)
    index = len(output_ids) - output_ids[::-1].index(151668)
except ValueError:
    index = 0

thinking_content = tokenizer.decode(output_ids[:index], skip_special_tokens=True).strip("\n")
content = tokenizer.decode(output_ids[index:], skip_special_tokens=True).strip("\n")

print("thinking content:", thinking_content) # no opening <think> tag
print("content:", content)
