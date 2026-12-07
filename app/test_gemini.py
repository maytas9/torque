import os
from dotenv import load_dotenv
from google import genai

load_dotenv()  # reads the .env file into environment variables

client = genai.Client()  # picks up GEMINI_API_KEY automatically
model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")

response = client.models.generate_content(
    model=model,
    contents="In two simple sentences, what is a mining safety officer?",
)
print(response.text)
