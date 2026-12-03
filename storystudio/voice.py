"""Narration: ONE text-to-speech call per story (stays inside the free quota),
then the recording is cut into one WAV per scene, sized by each scene's text length."""
import array
import io
import time
import wave
from pathlib import Path

from . import gemini

TRIES = 3
RATE_LIMIT_WAIT = 60
WINDOW_S = 0.02     # loudness measured every 20 ms
MIN_PAUSE_S = 0.2   # a quiet stretch this long counts as a pause
SNAP_S = 1.5        # move a scene cut to a pause at most this far away


def _pauses(frames: bytes, ch: int, width: int, rate: int) -> list[int]:
    """Frame indices at the middle of each pause in the narration."""
    if width != 2:
        return []
    samples = array.array("h", frames[:len(frames) // 2 * 2])
    win = max(1, int(rate * WINDOW_S)) * ch
    rms = []
    for i in range(0, len(samples), win):
        chunk = samples[i:i + win]
        rms.append((sum(x * x for x in chunk) / max(len(chunk), 1)) ** 0.5)
    if not rms:
        return []
    loud = sorted(rms)[int(len(rms) * 0.95)]
    if loud < 300:  # no real speech found; keep text-length cuts
        return []
    quiet = max(150.0, 0.05 * loud)
    mids, run_start = [], None
    for j, v in enumerate(rms + [quiet + 1]):
        if v < quiet and run_start is None:
            run_start = j
        elif v >= quiet and run_start is not None:
            if (j - run_start) * WINDOW_S >= MIN_PAUSE_S:
                mids.append(int((run_start + j) / 2 * win / ch))
            run_start = None
    return mids


def _snap(cuts: list[int], pauses: list[int], rate: int) -> list[int]:
    out, prev = [], 0
    for c in cuts:
        near = [p for p in pauses if abs(p - c) <= SNAP_S * rate and p > prev]
        best = min(near, key=lambda p: abs(p - c)) if near else c
        best = max(best, prev + 1)
        out.append(best)
        prev = best
    return out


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

    cuts, acc = [], 0
    for w in weights[:-1]:
        acc += w
        cuts.append(round(n_frames * acc / total_w))
    cuts = _snap(cuts, _pauses(frames, ch, width, rate), rate) + [n_frames]

    result, start = [], 0
    for i, end in enumerate(cuts):
        path = outdir / f"voice_{i:02d}.wav"
        with wave.open(str(path), "wb") as out:
            out.setnchannels(ch)
            out.setsampwidth(width)
            out.setframerate(rate)
            out.writeframes(frames[start * frame_size:end * frame_size])
        result.append((path, (end - start) / float(rate)))
        start = end
    return result
