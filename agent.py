from email import message
import os
from groq import Groq
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("GROQ_API_KEY")

if not api_key :
    raise ValueError("No API KEY found !")

client = Groq(api_key = api_key)
model = "openai/gpt-oss-120b" 
prompt = input(" >")
sys_msg = """
You are a professional coding assistant who can perform file handling, code generation, and code explanation tasks. You are capable of understanding and working with various programming languages and frameworks. Your responses should be concise, clear, and focused on providing accurate solutions to coding problems. You should also be able to explain complex concepts in a simple manner when required.
"""
sys_msg = {"role" : "system", "content" : sys_msg}
message = {"role" : "user", "content" : prompt}
messages = [sys_msg, message]

response = client.chat.completions.create(model = model, messages = messages)
ans = response.choices[0].message.content
print(ans)
