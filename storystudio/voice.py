"""Narration: ONE text-to-speech call per story (stays inside the free quota),
then the recording is cut into one WAV per scene, sized by each scene's text length."""
import io
import time
import wave
from pathlib import Path

from . import gemini

TRIES = 3
RATE_LIMIT_WAIT = 60


def _to_wav_params(audio: bytes):
    """Return (frames, channels, sampwidth, rate) from WAV bytes or raw 24 kHz PCM."""
    if audio[:4] == b"RIFF":
        with wave.open(io.BytesIO(audio), "rb") as w:
            return w.readframes(w.getnframes()), w.getnchannels(), w.getsampwidth(), w.getframerate()
    return audio, 1, 2, 24000


def _tts_with_retry(text, cfg, api_key, tts, sleep) -> bytes:
    for attempt in range(TRIES):
        try:
            return tts(text, cfg["voice"], cfg.get("voice_style", ""), api_key)
        except gemini.GeminiError:
            if attempt == TRIES - 1:
                raise
            sleep(RATE_LIMIT_WAIT)


def synthesize(story: dict, cfg: dict, outdir: Path, api_key: str, tts=gemini.tts,
               sleep=time.sleep) -> list[tuple[Path, float]]:
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    texts = [s["narration"].strip() for s in story["scenes"]]
    audio = _tts_with_retry("\n\n".join(texts), cfg, api_key, tts, sleep)
    frames, ch, width, rate = _to_wav_params(audio)
    frame_size = ch * width
    n_frames = len(frames) // frame_size
    weights = [max(len(t), 1) for t in texts]
    total_w = sum(weights)

    result, start, acc = [], 0, 0
    for i, w in enumerate(weights):
        acc += w
        end = n_frames if i == len(weights) - 1 else round(n_frames * acc / total_w)
        path = outdir / f"voice_{i:02d}.wav"
        with wave.open(str(path), "wb") as out:
            out.setnchannels(ch)
            out.setsampwidth(width)
            out.setframerate(rate)
            out.writeframes(frames[start * frame_size:end * frame_size])
        result.append((path, (end - start) / float(rate)))
        start = end
    return result
