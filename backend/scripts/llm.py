import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL = "gemini-3.5-flash-lite"  # if this name errors, check AI Studio for a current Flash model


def ask_llm(prompt: str) -> str:
    """Send a prompt to the LLM and return its text answer."""
    try:
        response = client.models.generate_content(model=MODEL, contents=prompt)
        return response.text
    except Exception as e:
        return f"[LLM error] {str(e)[:300]}"