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
        gemini.generate_text("x", "K", post=post)


def test_tts_requests_audio_with_voice():
    seen = {}

    def post(url, headers=None, json=None, timeout=None):
        seen["json"] = json
        return FakeResp(_resp({"type": "audio", "data": base64.b64encode(b"wav").decode()}))

    assert gemini.tts("hi", "Charon", "calm", "K", post=post) == b"wav"
    assert seen["json"]["response_format"] == {"type": "audio"}
    assert seen["json"]["generation_config"]["speech_config"] == [{"voice": "Charon"}]
