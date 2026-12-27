"""Provider fallback for vision-language model calls."""
from __future__ import annotations

import os
from dotenv import load_dotenv


def ask_llm(prompt: str, image_bytes: bytes | None = None) -> str:
    """Ask Gemini first, then Groq. Return an empty string on total failure."""
    load_dotenv()
    gemini_key = os.getenv("GEMINI_API_KEY")
    groq_key = os.getenv("GROQ_API_KEY")

    if gemini_key:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=gemini_key)
            contents: list = [prompt]
            if image_bytes:
                contents.append(types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"))
            response = client.models.generate_content(
                model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
                contents=contents,
                config=types.GenerateContentConfig(temperature=0.1),
            )
            result = getattr(response, "text", None)
            if result and result.strip():
                return result.strip()
        except Exception:
            pass

    if groq_key:
        try:
            from groq import Groq
            import base64

            client = Groq(api_key=groq_key)
            content: list[dict] = [{"type": "text", "text": prompt}]
            if image_bytes:
                encoded = base64.b64encode(image_bytes).decode("ascii")
                content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{encoded}"},
                })
            response = client.chat.completions.create(
                model=os.getenv("GROQ_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct"),
                messages=[{"role": "user", "content": content}],
                temperature=0.1,
            )
            result = response.choices[0].message.content
            if result and result.strip():
                return result.strip()
        except Exception:
            pass
    return ""
