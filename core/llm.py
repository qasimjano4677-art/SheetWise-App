"""One gateway for every AI call in SheetWise: Groq, Gemini and OpenRouter.

Text questions go to Groq first because it is the fastest. Photos go to Gemini first
because it is best at finding objects. OpenRouter is always the third choice.
A model that fails is skipped for a while, so nobody waits for it again.

Keys come from the .env file (on a laptop) or from Streamlit secrets (online).
"""
from __future__ import annotations

import base64
import os
import re
import threading
import time
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

GROQ_TEXT_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
GROQ_VISION_MODELS = ["qwen/qwen3.8-27b"]
GEMINI_TEXT_MODELS = ["gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash"]
GEMINI_VISION_MODELS = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"]
OPENROUTER_MODELS = ["openrouter/free"]            # picks a free model that fits the request
GROQ_VOICE_MODELS = ["whisper-large-v3-turbo", "whisper-large-v3"]

# The lowest thinking level that each Gemini model allows. Less thinking means a faster answer.
GEMINI_THINKING = {"gemini-3.8-flash": "LOW", "gemini-3.6-flash": "MINIMAL", "gemini-3.5-flash-lite": "MINIMAL"}
KEYS = ("GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY")
TEXT_TIMEOUT, PHOTO_TIMEOUT = 20, 45               # seconds

_last_error = ""
_last_model = ""
_skip_until: dict[str, float] = {}


def _models(setting: str, defaults: list[str]) -> list[str]:
    chosen = os.getenv(setting, "").strip()
    return list(dict.fromkeys(([chosen] if chosen else []) + defaults))


def _key(name: str) -> str:
    value = os.getenv(name, "").strip()
    return "" if value.lower().startswith("your") else value


def ai_ready() -> bool:
    """True when at least one key has been added."""
    return any(_key(name) for name in KEYS)


def voice_ready() -> bool:
    """Voice needs Groq or Gemini. OpenRouter's free models only read text and pictures."""
    return bool(_key("GROQ_API_KEY") or _key("GEMINI_API_KEY"))


def last_error() -> str:
    """Why the latest AI call failed. Empty if it worked."""
    return _last_error


def last_model() -> str:
    return _last_model


def _short(exc: Exception) -> str:
    text = str(exc)
    for name in KEYS:
        if _key(name):
            text = text.replace(_key(name), "***")
    return text.replace("\n", " ")[:160]


# ------------------------------------------------------------------ providers
@lru_cache(maxsize=4)
def _gemini_client(key: str):
    from google import genai
    return genai.Client(api_key=key)


@lru_cache(maxsize=4)
def _groq_client(key: str):
    from groq import Groq
    return Groq(api_key=key, max_retries=0)


def _gemini(model: str, prompt: str, media: bytes | None, mime: str, timeout: int) -> str:
    from google.genai import types
    contents: list = [prompt]
    if media:
        contents.append(types.Part.from_bytes(data=media, mime_type=mime))
    level = GEMINI_THINKING.get(model)
    config = types.GenerateContentConfig(
        http_options=types.HttpOptions(timeout=timeout * 1000),
        thinking_config=types.ThinkingConfig(thinking_level=level) if level else None)
    reply = _gemini_client(_key("GEMINI_API_KEY")).models.generate_content(
        model=model, contents=contents, config=config)
    return reply.text or ""


def _chat_content(prompt: str, media: bytes | None, mime: str):
    if not media:
        return prompt
    data = base64.b64encode(media).decode("ascii")
    return [{"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}}]


def _groq(model: str, prompt: str, media: bytes | None, mime: str, timeout: int) -> str:
    extra = {"reasoning_effort": "low"} if "gpt-oss" in model else {}
    reply = _groq_client(_key("GROQ_API_KEY")).chat.completions.create(
        model=model, timeout=timeout, **extra,
        messages=[{"role": "user", "content": _chat_content(prompt, media, mime)}])
    return reply.choices[0].message.content or ""


def _openrouter(model: str, prompt: str, media: bytes | None, mime: str, timeout: int) -> str:
    import httpx
    reply = httpx.post(
        "https://openrouter.ai/api/v1/chat/completions", timeout=timeout,
        headers={"Authorization": f"Bearer {_key('OPENROUTER_API_KEY')}", "X-Title": "SheetWise"},
        json={"model": model, "messages": [{"role": "user", "content": _chat_content(prompt, media, mime)}]})
    if reply.status_code != 200:
        raise RuntimeError(f"Error code {reply.status_code}: {reply.text}")
    data = reply.json()
    if data.get("error"):
        raise RuntimeError(f"OpenRouter: {data['error']}")
    return data["choices"][0]["message"].get("content") or ""


# ------------------------------------------------------------------ choosing a model
def _run(attempts: list[tuple]) -> str:
    """Try each (name, function) in turn and return the first real answer."""
    global _last_error, _last_model
    _last_error = _last_model = ""
    if not attempts:
        _last_error = "No API key has been added."
        return ""
    now = time.monotonic()
    ready = [a for a in attempts if _skip_until.get(a[0], 0) <= now] or attempts
    errors = []
    for name, call in ready:
        try:
            text = call().strip()
            if text:
                _last_model = name
                _skip_until.pop(name, None)
                return text
            errors.append(f"{name}: empty reply")
        except Exception as exc:            # any provider error means: try the next model
            errors.append(f"{name}: {_short(exc)}")
            lasting = re.search(r"\b(400|401|403|404|410)\b", str(exc))
            _skip_until[name] = time.monotonic() + (600 if lasting else 60)
    _last_error = " | ".join(errors)
    return ""


def ask_llm(prompt: str, image_bytes: bytes | None = None, prefer: str = "") -> str:
    """Return the AI's answer, or an empty string when no AI is available.

    prefer="gemini" puts Gemini first, which is useful for answers written in Urdu.
    """
    timeout = PHOTO_TIMEOUT if image_bytes else TEXT_TIMEOUT
    groq = (_groq, "GROQ_API_KEY", _models("GROQ_VISION_MODEL", GROQ_VISION_MODELS) if image_bytes
            else _models("GROQ_MODEL", GROQ_TEXT_MODELS))
    gemini = (_gemini, "GEMINI_API_KEY",
              _models("GEMINI_MODEL", GEMINI_VISION_MODELS if image_bytes else GEMINI_TEXT_MODELS))
    openrouter = (_openrouter, "OPENROUTER_API_KEY", _models("OPENROUTER_MODEL", OPENROUTER_MODELS))
    order = [gemini, groq, openrouter] if image_bytes or prefer == "gemini" else [groq, gemini, openrouter]
    attempts = []
    for call, key, models in order:
        if _key(key):
            attempts += [(m, lambda c=call, m=m: c(m, prompt, image_bytes, "image/jpeg", timeout)) for m in models]
    return _run(attempts)


# ------------------------------------------------------------------ voice
def has_hindi_script(text: str) -> bool:
    return bool(re.search(r"[\u0900-\u097f]", text))


def _whisper(model: str, audio: bytes) -> str:
    def listen(**extra) -> str:
        reply = _groq_client(_key("GROQ_API_KEY")).audio.transcriptions.create(
            model=model, file=("question.wav", audio), timeout=PHOTO_TIMEOUT, **extra)
        return reply.text or ""
    text = listen()
    # Spoken Urdu and Hindi sound alike. If it was written in Hindi script, ask for Urdu.
    return listen(language="ur") if has_hindi_script(text) else text


def transcribe(audio: bytes) -> str:
    """Turn a recorded question into text. Returns an empty string if that fails."""
    prompt = ("Write down exactly what is said in this recording. It is a question about cutting wall panel sheets. "
              "Write Urdu in Urdu script, never in Hindi script. Write English in English. Return only the words.")
    attempts = []
    if _key("GROQ_API_KEY"):
        attempts += [(m, lambda m=m: _whisper(m, audio)) for m in GROQ_VOICE_MODELS]
    if _key("GEMINI_API_KEY"):
        attempts += [(m, lambda m=m: _gemini(m, prompt, audio, "audio/wav", PHOTO_TIMEOUT))
                     for m in GEMINI_TEXT_MODELS]
    return _run(attempts)


def warm_up() -> None:
    """Load the AI libraries in the background, so that the first answer is not slow."""
    def load():
        try:
            if _key("GROQ_API_KEY"):
                _groq_client(_key("GROQ_API_KEY"))
            if _key("GEMINI_API_KEY"):
                _gemini_client(_key("GEMINI_API_KEY"))
        except Exception:
            pass                            # the real call will report the problem
    threading.Thread(target=load, daemon=True).start()
