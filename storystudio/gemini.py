"""Small REST client for the Gemini Interactions API (text + text-to-speech)."""
import base64
import os

import requests

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
DEFAULT_TEXT_MODEL = "gemini-3.8-flash"
DEFAULT_TTS_MODEL = "gemini-3.8-flash-tts"


class GeminiError(RuntimeError):
    pass


def _model_outputs(resp):
    for step in resp.get("steps") or []:
        if step.get("type") == "model_output":
            yield from step.get("content") or []


def extract_text(resp: dict) -> str:
    text = "".join(c.get("text", "") for c in _model_outputs(resp) if c.get("type") == "text")
    if not text.strip():
        raise GeminiError(f"Gemini returned no text: {str(resp)[:300]}")
    return text


def extract_audio(resp: dict) -> bytes:
    blocks = [c for c in _model_outputs(resp) if c.get("type") == "audio" and c.get("data")]
    if not blocks:
        raise GeminiError(f"Gemini returned no audio: {str(resp)[:300]}")
    return base64.b64decode(blocks[-1]["data"])


def _call(body: dict, api_key: str, post) -> dict:
    r = post(URL, headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
             json=body, timeout=180)
    try:
        data = r.json()
    except ValueError:
        raise GeminiError(f"Gemini HTTP {r.status_code}: {r.text[:300]}")
    if r.status_code >= 400 or "error" in data:
        msg = (data.get("error") or {}).get("message", r.text[:300])
        raise GeminiError(f"Gemini HTTP {r.status_code}: {msg}")
    return data


def generate_text(prompt: str, api_key: str, model: str | None = None, post=requests.post) -> str:
    model = model or os.environ.get("GEMINI_TEXT_MODEL") or DEFAULT_TEXT_MODEL
    return extract_text(_call({"model": model, "input": prompt}, api_key, post))


def tts(text: str, voice: str, style: str, api_key: str, model: str | None = None,
        post=requests.post) -> bytes:
    model = model or os.environ.get("GEMINI_TTS_MODEL") or DEFAULT_TTS_MODEL
    content = {"type": "text", "text": text}
    if style:
        content["annotations"] = [{"type": "speech_metadata", "style": style}]
    body = {
        "model": model,
        "input": [{"type": "user_input", "content": [content]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }
    return extract_audio(_call(body, api_key, post))
