import json
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL = "gemini-3.5-flash-lite"   # change here if Google retires this model


class LLMError(Exception):
    """kind is 'quota', 'unavailable', or 'bad_output'."""

    def __init__(self, message: str, kind: str = "unavailable"):
        super().__init__(message)
        self.kind = kind


def _convert(e: Exception) -> LLMError:
    text = str(e)
    if getattr(e, "code", None) == 429 or "RESOURCE_EXHAUSTED" in text:
        return LLMError(text[:300], "quota")
    return LLMError(text[:300], "unavailable")


def _generate(prompt: str, **config) -> str:
    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.2, **config),
        )
        return response.text or ""
    except Exception as e:
        raise _convert(e) from e


def ask_llm(prompt: str) -> str:
    """Return the model's answer, or raise LLMError."""
    text = _generate(prompt)
    if not text.strip():
        raise LLMError("The model returned an empty answer", "bad_output")
    return text


def ask_llm_json(prompt: str) -> dict:
    """Return the model's JSON answer as a dict, or raise LLMError."""
    text = _generate(prompt, response_mime_type="application/json").strip()
    if text.startswith("```"):   # some models wrap JSON in code fences
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:]
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise LLMError("The model returned invalid JSON", "bad_output") from e