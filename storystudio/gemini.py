"""Small REST client for the Gemini Interactions API (text + text-to-speech)."""
import base64
import os
import time

import requests

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
DEFAULT_TEXT_MODEL = "gemini-3.8-flash"
DEFAULT_TTS_MODEL = "gemini-3.8-flash-tts"
FALLBACK_TEXT_MODEL = "gemini-3.5-flash-lite"
FALLBACK_TTS_MODEL = "gemini-3.8-flash-lite-tts"
TRANSIENT = {429, 500, 502, 503, 504}
WAITS = [20, 40]  # seconds between the 3 attempts
TTS_TIMEOUT = 300  # a whole story's narration can take a few minutes to generate


class GeminiError(RuntimeError):
    pass


class GeminiBusy(GeminiError):
    """Google is overloaded or rate-limiting; worth retrying / switching model."""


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


def _call_once(body: dict, api_key: str, post, timeout: int = 180) -> dict:
    try:
        r = post(URL, headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                 json=body, timeout=timeout)
    except requests.RequestException as e:  # slow or dropped connection: worth retrying
        raise GeminiBusy(f"Gemini connection problem: {type(e).__name__}: {e}")
    try:
        data = r.json()
    except ValueError:
        data = {"error": {"message": r.text[:300]}}
    if r.status_code >= 400 or "error" in data:
        msg = (data.get("error") or {}).get("message", r.text[:300])
        err = GeminiBusy if r.status_code in TRANSIENT else GeminiError
        raise err(f"Gemini HTTP {r.status_code}: {msg}")
    return data


def _call(body: dict, api_key: str, post, sleep, timeout: int = 180) -> dict:
    for attempt in range(len(WAITS) + 1):
        try:
            return _call_once(body, api_key, post, timeout)
        except GeminiBusy:
            if attempt == len(WAITS):
                raise
            sleep(WAITS[attempt])


def _with_fallback(body: dict, fallback: str, api_key: str, post, sleep, timeout: int = 180) -> dict:
    try:
        return _call(body, api_key, post, sleep, timeout)
    except GeminiBusy:
        if body["model"] == fallback:
            raise
        return _call({**body, "model": fallback}, api_key, post, sleep, timeout)


def generate_text(prompt: str, api_key: str, model: str | None = None, post=requests.post,
                  sleep=time.sleep) -> str:
    model = model or os.environ.get("GEMINI_TEXT_MODEL") or DEFAULT_TEXT_MODEL
    return extract_text(_with_fallback({"model": model, "input": prompt}, FALLBACK_TEXT_MODEL,
                                       api_key, post, sleep))


def tts(text: str, voice: str, style: str, api_key: str, model: str | None = None,
        post=requests.post, sleep=time.sleep) -> bytes:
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
    return extract_audio(_with_fallback(body, FALLBACK_TTS_MODEL, api_key, post, sleep, timeout=TTS_TIMEOUT))
