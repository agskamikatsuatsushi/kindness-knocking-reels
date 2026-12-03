"""Makes one vertical picture per scene with the free Pollinations API."""
import time
from pathlib import Path
from urllib.parse import quote

import requests


class ImageError(RuntimeError):
    pass


ANON_GAP = 16      # anonymous tier allows 1 request per 15 s
RETRY_WAIT = 20
TRIES = 3
MIN_BYTES = 2000


def full_prompt(scene_prompt: str, characters: list[dict], style: str) -> str:
    cast = "; ".join(f"{c['name']}: {c['look']}" for c in characters)
    return f"{style}. Characters (keep exactly this look): {cast}. Scene: {scene_prompt}. No text, no captions, no watermark."


def image_url(prompt: str, seed: int, key: str | None = None) -> str:
    p = quote(prompt, safe="")
    if key:
        return f"https://gen.pollinations.ai/image/{p}?width=1080&height=1920&seed={seed}&model=flux&nologo=true&key={quote(key)}"
    return f"https://image.pollinations.ai/prompt/{p}?width=1080&height=1920&seed={seed}&nologo=true&model=flux"


def _fetch_one(url: str, get, sleep) -> bytes:
    problem = ""
    for attempt in range(TRIES):
        if attempt:
            sleep(RETRY_WAIT)
        try:
            r = get(url, timeout=180)
        except requests.RequestException as e:
            problem = str(e)
            continue
        ctype = r.headers.get("content-type", "")
        if r.status_code == 200 and ctype.startswith("image/") and len(r.content) >= MIN_BYTES:
            return r.content
        problem = f"HTTP {r.status_code} {ctype}"
    raise ImageError(f"Image failed after {TRIES} tries: {problem}")


def fetch_all(story: dict, style: str, outdir: Path, seed: int, key: str | None = None,
              get=requests.get, sleep=time.sleep) -> list[Path]:
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, scene in enumerate(story["scenes"]):
        if i and not key:
            sleep(ANON_GAP)
        url = image_url(full_prompt(scene["image_prompt"], story["characters"], style), seed, key)
        path = outdir / f"scene_{i:02d}.jpg"
        path.write_bytes(_fetch_one(url, get, sleep))
        paths.append(path)
    return paths
