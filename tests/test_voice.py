import io
import wave

import pytest

from storystudio import gemini, voice


def _silent_wav(seconds=1.5, rate=24000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


STORY = {"scenes": [{"narration": "One two."}, {"narration": "Three four five six."}]}
CFG = {"voice": "Charon", "voice_style": "calm"}


def test_one_tts_call_for_whole_story(tmp_path):
    calls = []

    def tts(text, voice_name, style, api_key):
        calls.append((text, voice_name, style, api_key))
        return _silent_wav(3.0)

    voice.synthesize(STORY, CFG, tmp_path, "K", tts=tts, sleep=lambda s: None)
    assert len(calls) == 1
    assert calls[0] == ("One two.\n\nThree four five six.", "Charon", "calm", "K")


def test_split_into_scene_wavs_by_text_length(tmp_path):
    out = voice.synthesize(STORY, CFG, tmp_path, "K", tts=lambda *a: _silent_wav(3.0),
                           sleep=lambda s: None)
    assert [p.name for p, _ in out] == ["voice_00.wav", "voice_01.wav"]
    total = sum(d for _, d in out)
    assert abs(total - 3.0) < 0.01
    assert out[1][1] > out[0][1]  # longer text gets more time
    with wave.open(str(out[1][0])) as w:
        assert abs(w.getnframes() / w.getframerate() - out[1][1]) < 0.01


def test_raw_pcm_is_wrapped_as_24k_wav(tmp_path):
    pcm = b"\x00\x00" * 48000  # 2 s at 24 kHz mono 16-bit, no RIFF header
    out = voice.synthesize({"scenes": [{"narration": "One."}]}, {"voice": "v", "voice_style": ""},
                           tmp_path, "K", tts=lambda *a: pcm, sleep=lambda s: None)
    assert abs(out[0][1] - 2.0) < 0.01


def test_retries_after_rate_limit(tmp_path):
    replies = [gemini.GeminiError("Gemini HTTP 429: quota"), _silent_wav(1.0)]
    sleeps = []

    def tts(*a):
        r = replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    voice.synthesize(STORY, CFG, tmp_path, "K", tts=tts, sleep=sleeps.append)
    assert sleeps == [60]


def test_gives_up_after_3_tries(tmp_path):
    def tts(*a):
        raise gemini.GeminiError("Gemini HTTP 429: quota")

    with pytest.raises(gemini.GeminiError):
        voice.synthesize(STORY, CFG, tmp_path, "K", tts=tts, sleep=lambda s: None)
