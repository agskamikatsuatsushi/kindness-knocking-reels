"""Makes one picture per scene.

Primary: Cloudflare Workers AI (flux-1-schnell), free 10,000 neurons/day, when
CF_ACCOUNT_ID + CF_AI_TOKEN are set (~100 neurons per picture).
Fallback: Pollinations anonymous tier (one picture per 45 s per IP, max 768 px).
The renderer crops/scales any picture to 1080x1920.
"""
import base64
import time
from pathlib import Path
from urllib.parse import quote

import requests


class ImageError(RuntimeError):
    pass


class ImageQuota(ImageError):
    """Cloudflare's free daily allocation is used up."""


class ImageRejected(ImageError):
    """The image service's safety filter refused this prompt."""


ANON_GAP = 50      # Pollinations free tier: one request at least 45 s apart
RETRY_WAIT = 50
TRIES = 4
MIN_BYTES = 2000
CF_MODEL = "@cf/black-forest-labs/flux-1-schnell"
CF_STEPS = 4         # flux-schnell is built for few steps; halves the neuron cost
MAX_PICTURES = 5     # per video; a picture may cover two or more scenes in a row
CF_TRIES = 3
CF_WAIT = 10


def full_prompt(scene_prompt: str, characters: list[dict], style: str) -> str:
    cast = "; ".join(f"{c['name']}: {c['look']}" for c in characters)
    return (f"{style}. Characters (keep exactly this look): {cast}. Scene: {scene_prompt}. "
            f"Main subject centered in the frame. No text, no captions, no watermark.")


def safer_prompts(scene_prompt: str, characters: list[dict], style: str) -> list[str]:
    """Full prompt first; if a safety filter refuses it, drop the character
    descriptions; last resort is a neutral scene in the same style."""
    return [
        full_prompt(scene_prompt, characters, style),
        f"{style}. Scene: {scene_prompt}. Family friendly, fully clothed adults. No text.",
        f"{style}. A calm, cozy everyday place with warm light, no people. No text.",
    ]


def _cloudflare_safe(prompts: list[str], account: str, token: str, post, sleep) -> bytes:
    last = None
    for prompt in prompts:
        try:
            return _cloudflare(prompt, account, token, post, sleep)
        except ImageRejected as e:
            last = e
            print(f"      Picture prompt refused by safety filter, trying a safer one...", flush=True)
    raise last


def image_url(prompt: str, seed: int, key: str | None = None) -> str:
    p = quote(prompt, safe="")
    if key:
        return f"https://gen.pollinations.ai/image/{p}?width=1080&height=1920&seed={seed}&model=flux&nologo=true&key={quote(key)}"
    return f"https://image.pollinations.ai/prompt/{p}?width=432&height=768&seed={seed}"


def _retry_after(r) -> int:
    try:
        return int(float(r.headers.get("retry-after", ""))) + 1
    except ValueError:
        return RETRY_WAIT


def _pollinations(url: str, get, sleep) -> bytes:
    problem = ""
    for attempt in range(TRIES):
        try:
            r = get(url, timeout=180)
        except requests.RequestException as e:
            problem, wait = str(e), RETRY_WAIT
        else:
            ctype = r.headers.get("content-type", "")
            if r.status_code == 200 and ctype.startswith("image/") and len(r.content) >= MIN_BYTES:
                return r.content
            problem = f"HTTP {r.status_code} {ctype}"
            wait = _retry_after(r) if r.status_code in (402, 429, 503) else RETRY_WAIT
        if attempt < TRIES - 1:
            sleep(wait)
    raise ImageError(f"Pollinations image failed after {TRIES} tries: {problem}")


def _cloudflare(prompt: str, account: str, token: str, post, sleep) -> bytes:
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{CF_MODEL}"
    problem = ""
    for attempt in range(CF_TRIES):
        try:
            r = post(url, headers={"Authorization": f"Bearer {token}"},
                     json={"prompt": prompt[:2048], "steps": CF_STEPS}, timeout=120)
            data = r.json()
        except (requests.RequestException, ValueError) as e:
            problem = str(e)
        else:
            img = (data.get("result") or {}).get("image")
            if r.status_code == 200 and data.get("success") and img:
                raw = base64.b64decode(img)
                if len(raw) >= MIN_BYTES:
                    return raw
            errs = "; ".join(e.get("message", "") for e in data.get("errors") or [])
            problem = f"HTTP {r.status_code} {errs}".strip()
            if "daily free allocation" in errs.lower() or "neurons" in errs.lower():
                raise ImageQuota(f"Cloudflare free quota used up: {errs}")
            if "nsfw" in errs.lower():
                raise ImageRejected(f"Cloudflare refused prompt: {errs}")
            if r.status_code == 400:  # our request is wrong; retrying won't help
                break
        if attempt < CF_TRIES - 1:
            sleep(CF_WAIT)
    raise ImageError(f"Cloudflare image failed: {problem}")


def _groups(n_scenes: int, max_pictures: int = MAX_PICTURES) -> list[int]:
    """Picture index for each scene, in order, using at most max_pictures."""
    k = max(1, min(n_scenes, max_pictures))
    return [i * k // n_scenes for i in range(n_scenes)]


def fetch_all(story: dict, style: str, outdir: Path, seed: int, key: str | None = None,
              cf_account: str | None = None, cf_token: str | None = None,
              get=requests.get, post=requests.post, sleep=time.sleep,
              max_pictures: int = MAX_PICTURES, on_picture=None) -> list[Path]:
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    scenes = story["scenes"]
    groups = _groups(len(scenes), max_pictures)
    use_cf = bool(cf_account and cf_token)
    pictures, pollinations_done = [], 0
    for j in range(max(groups) + 1 if groups else 0):
        scene = scenes[groups.index(j)]
        data = None
        if use_cf:
            try:
                data = _cloudflare_safe(safer_prompts(scene["image_prompt"], story["characters"], style),
                                        cf_account, cf_token, post, sleep)
                if on_picture:
                    on_picture()
            except ImageQuota:
                use_cf = False
                if pictures:  # reuse what we have rather than depend on a flaky fallback
                    print(f"      Cloudflare free quota used up; reusing {len(pictures)} picture(s)...", flush=True)
                    break
                print("      Cloudflare free quota used up today; using Pollinations (slower)...", flush=True)
        if data is None:
            if pollinations_done and not key:
                sleep(ANON_GAP)
            prompt = full_prompt(scene["image_prompt"], story["characters"], style)
            data = _pollinations(image_url(prompt, seed, key), get, sleep)
            pollinations_done += 1
        path = outdir / f"scene_{j:02d}.jpg"
        path.write_bytes(data)
        pictures.append(path)
    if len(pictures) < max(groups) + 1:
        groups = _groups(len(scenes), len(pictures))
    return [pictures[g] for g in groups]
