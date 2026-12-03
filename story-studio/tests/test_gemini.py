import base64
import pytest

from storystudio import gemini


def _resp(*contents):
    return {"steps": [{"type": "user_input", "content": [{"type": "text", "text": "ignored"}]},
                      {"type": "model_output", "content": list(contents)}]}


def test_extract_text_joins_model_output():
    r = _resp({"type": "text", "text": "Hello "}, {"type": "text", "text": "world"})
    assert gemini.extract_text(r) == "Hello world"


def test_extract_audio_takes_last_audio_block():
    a = base64.b64encode(b"first").decode()
    b = base64.b64encode(b"second").decode()
    r = _resp({"type": "audio", "data": a}, {"type": "audio", "data": b})
    assert gemini.extract_audio(r) == b"second"


def test_extract_audio_missing_raises():
    with pytest.raises(gemini.GeminiError):
        gemini.extract_audio(_resp({"type": "text", "text": "no audio"}))


class FakeResp:
    def __init__(self, data, status=200):
        self._d, self.status_code, self.text = data, status, str(data)

    def json(self):
        return self._d


def test_generate_text_sends_model_and_key():
    seen = {}

    def post(url, headers=None, json=None, timeout=None):
        seen.update(url=url, headers=headers, json=json)
        return FakeResp(_resp({"type": "text", "text": "ok"}))

    out = gemini.generate_text("write", "KEY", model="m-1", post=post)
    assert out == "ok"
    assert seen["url"].endswith("/v1beta/interactions")
    assert seen["headers"]["x-goog-api-key"] == "KEY"
    assert seen["json"]["model"] == "m-1"


def test_http_error_raises_with_body():
    def post(url, headers=None, json=None, timeout=None):
        return FakeResp({"error": {"message": "quota"}}, status=429)

    with pytest.raises(gemini.GeminiError, match="quota"):
        gemini.generate_text("x", "K", post=post, sleep=lambda s: None)


def test_tts_requests_audio_with_voice():
    seen = {}

    def post(url, headers=None, json=None, timeout=None):
        seen["json"] = json
        return FakeResp(_resp({"type": "audio", "data": base64.b64encode(b"wav").decode()}))

    assert gemini.tts("hi", "Charon", "calm", "K", post=post) == b"wav"
    assert seen["json"]["response_format"] == {"type": "audio"}
    assert seen["json"]["generation_config"]["speech_config"] == [{"voice": "Charon"}]


def test_retries_on_503_then_succeeds():
    replies = [FakeResp({"error": {"message": "high demand"}}, status=503),
               FakeResp(_resp({"type": "text", "text": "ok"}))]
    sleeps = []
    out = gemini.generate_text("x", "K", model="m", post=lambda url, **kw: replies.pop(0),
                               sleep=sleeps.append)
    assert out == "ok" and sleeps == [20]


def test_falls_back_to_lite_model_when_primary_busy():
    models = []

    def post(url, headers=None, json=None, timeout=None):
        models.append(json["model"])
        if json["model"] == "busy-model":
            return FakeResp({"error": {"message": "high demand"}}, status=503)
        return FakeResp(_resp({"type": "text", "text": "ok"}))

    out = gemini.generate_text("x", "K", model="busy-model", post=post, sleep=lambda s: None)
    assert out == "ok"
    assert models[-1] == gemini.FALLBACK_TEXT_MODEL and models.count("busy-model") == 3


def test_bad_request_is_not_retried():
    calls = []

    def post(url, **kw):
        calls.append(1)
        return FakeResp({"error": {"message": "API key not valid"}}, status=400)

    with pytest.raises(gemini.GeminiError, match="API key not valid"):
        gemini.generate_text("x", "K", model="m", post=post, sleep=lambda s: None)
    assert len(calls) == 1


def test_tts_falls_back_to_lite_tts_model():
    models = []

    def post(url, headers=None, json=None, timeout=None):
        models.append(json["model"])
        if json["model"] != gemini.FALLBACK_TTS_MODEL:
            return FakeResp({"error": {"message": "high demand"}}, status=503)
        return FakeResp(_resp({"type": "audio", "data": base64.b64encode(b"wav").decode()}))

    assert gemini.tts("hi", "Charon", "", "K", post=post, sleep=lambda s: None) == b"wav"
    assert models[-1] == gemini.FALLBACK_TTS_MODEL
