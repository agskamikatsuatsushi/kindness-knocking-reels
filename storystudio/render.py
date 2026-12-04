"""Turns pictures + narration + captions into a vertical 1080x1920 MP4."""
import math
import subprocess
from pathlib import Path

FPS = 25
ZOOM_END = 1.12


class RenderError(RuntimeError):
    pass


def _ff(args: list[str], run, cwd=None) -> None:
    r = run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args],
            capture_output=True, text=True, cwd=cwd)
    if r.returncode != 0:
        raise RenderError(f"ffmpeg failed: {(r.stderr or '').strip()[-600:]}")


def _scene_clip(image: Path, wav: Path, seconds: float, out: Path, run, zoom_out: bool = False) -> None:
    frames = max(1, math.ceil(seconds * FPS))
    if zoom_out:  # same picture as the previous scene: continue smoothly back out
        zoom = f"max({ZOOM_END}-{ZOOM_END - 1:.3f}*on/{frames},1)"
    else:
        zoom = f"min(1+{ZOOM_END - 1:.3f}*on/{frames},{ZOOM_END})"
    vf = (f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
          f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps={FPS},"
          f"format=yuv420p")
    _ff(["-i", str(image), "-i", str(wav), "-vf", vf, "-frames:v", str(frames),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2", "-shortest", str(out)], run)


def render(images: list[Path], audio: list[tuple[Path, float]], ass_text: str, out: Path,
           run=subprocess.run) -> Path:
    out = Path(out)
    work = out.parent / f"{out.stem}_parts"
    work.mkdir(parents=True, exist_ok=True)
    clips = []
    for i, (img, (wav, secs)) in enumerate(zip(images, audio)):
        clip = work / f"clip_{i:02d}.mp4"
        repeat = i > 0 and Path(img) == Path(images[i - 1])
        _scene_clip(Path(img), Path(wav), secs, clip, run, zoom_out=repeat)
        clips.append(clip)
    (work / "list.txt").write_text("".join(f"file '{c.name}'\n" for c in clips))
    _ff(["-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "joined.mp4"], run, cwd=work)
    (work / "subs.ass").write_text(ass_text, encoding="utf-8")
    vf = "ass=subs.ass"  # all on-screen text lives in the ASS file
    _ff(["-i", "joined.mp4", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
         "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(out.resolve())], run, cwd=work)
    return out
