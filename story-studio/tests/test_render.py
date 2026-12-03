import json
import math
import struct
import subprocess
import wave

from PIL import Image

from storystudio import render, subtitles


def _sine(path, seconds=1.0, rate=24000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 10)))
                               for i in range(int(seconds * rate))))


def test_render_produces_playable_mp4(tmp_path):
    imgs = []
    for i, color in enumerate(["red", "blue"]):
        p = tmp_path / f"scene_{i}.jpg"
        Image.new("RGB", (1080, 1920), color).save(p)
        imgs.append(p)
    audio = []
    for i in range(2):
        p = tmp_path / f"voice_{i}.wav"
        _sine(p)
        audio.append((p, 1.0))
    ass = subtitles.build_ass(["Hello there friend", "It's {fine}"], [1.0, 1.0])
    out = render.render(imgs, audio, ass, tmp_path / "out.mp4")
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height,codec_type",
         "-of", "json", str(out)], capture_output=True, text=True, check=True).stdout)
    assert abs(float(probe["format"]["duration"]) - 2.0) < 0.3
    v = [s for s in probe["streams"] if s["codec_type"] == "video"][0]
    assert (v["width"], v["height"]) == (1080, 1920)
    assert any(s["codec_type"] == "audio" for s in probe["streams"])


def test_render_raises_with_ffmpeg_message(tmp_path):
    import pytest
    bad = tmp_path / "missing.jpg"
    wav = tmp_path / "v.wav"
    _sine(wav)
    with pytest.raises(render.RenderError):
        render.render([bad], [(wav, 1.0)], subtitles.build_ass(["x"], [1.0]), tmp_path / "o.mp4")



def test_render_burns_only_the_ass_overlay(tmp_path):
    calls = []

    class Ok:
        returncode, stderr = 0, ""

    render.render([tmp_path / "a.jpg"], [(tmp_path / "a.wav", 1.0)], "", tmp_path / "o.mp4",
                  run=lambda args, **kw: calls.append(args) or Ok())
    vf = calls[-1][calls[-1].index("-vf") + 1]
    assert vf == "ass=subs.ass" and "drawtext" not in vf
