"""Single gateway for all optional LLM calls."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

try:
    from dotenv import load_dotenv
    # The .env file is deliberately searched from the working directory/parents.
    load_dotenv()
except Exception:
    pass


def ask_llm(prompt: str, image_bytes: bytes | None = None) -> str:
    """Ask Gemini first, then Groq. Return an empty string if neither works."""
    gemini_key = os.getenv("GEMINI_API_KEY")
    groq_key = os.getenv("GROQ_API_KEY")
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    groq_model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    if gemini_key:
        try:
            from google import genai
            from google.genai import types
            client = genai.Client(api_key=gemini_key)
            contents = [prompt]
            if image_bytes:
                contents.append(types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"))
            response = client.models.generate_content(model=gemini_model, contents=contents)
            result = getattr(response, "text", None)
            if result and result.strip():
                return result.strip()
        except Exception:
            pass

    if groq_key:
        try:
            from groq import Groq
            client = Groq(api_key=groq_key)
            if image_bytes:
                # Groq fallback is text-only here; no image is sent.
                prompt += "\n(Note: image input was not sent to the Groq fallback.)"
            response = client.chat.completions.create(
                model=groq_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
            )
            result = response.choices[0].message.content
            if result and result.strip():
                return result.strip()
        except Exception:
            pass
    return ""
