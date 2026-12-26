"""LLM provider wrapper. All model calls are kept in this module."""
from __future__ import annotations
import os
from pathlib import Path
from dotenv import load_dotenv

# Load the .env file from the project directory containing the rag package.
load_dotenv(Path.cwd() / ".env")


def ask_llm(prompt: str, image_bytes: bytes | None = None) -> str:
    """Try Gemini, then Groq. Return an empty string when unavailable."""
    gemini_key = os.getenv("GEMINI_API_KEY")
    groq_key = os.getenv("GROQ_API_KEY")
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    groq_model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    errors: list[str] = []

    if gemini_key:
        try:
            from google import genai
            from google.genai import types
            client = genai.Client(api_key=gemini_key)
            contents = [prompt]
            if image_bytes is not None:
                contents.append(types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"))
            response = client.models.generate_content(model=gemini_model, contents=contents)
            answer = getattr(response, "text", None)
            if answer and answer.strip():
                return answer.strip()
            errors.append("Gemini returned an empty response.")
        except Exception as exc:
            errors.append(f"Gemini unavailable: {exc}")

    if groq_key:
        try:
            from groq import Groq
            client = Groq(api_key=groq_key)
            response = client.chat.completions.create(
                model=groq_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
            )
            answer = response.choices[0].message.content
            if answer and answer.strip():
                return answer.strip()
            errors.append("Groq returned an empty response.")
        except Exception as exc:
            errors.append(f"Groq unavailable: {exc}")

    if not gemini_key and not groq_key:
        return ""
    return ""
