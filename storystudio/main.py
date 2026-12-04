"""Runs one full cycle: story -> images -> voice -> video -> (post) for one Page.

Usage: python -m storystudio.main --page karma|kindness [--dry-run]
"""
import argparse
import datetime
import json
import os
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import config, history, images, publish, render, story, subtitles, voice


class SetupError(RuntimeError):
    pass


# Cloudflare free plan: 10,000 neurons/day (resets 00:00 UTC = 07:00 WIB).
# 40 pictures/day keeps a wide safety margin; 6 videos x 5 pictures = 30.
DAILY_PICTURE_BUDGET = 40
MAX_PICTURES = 5
MIN_PICTURES = 3


@dataclass
class Deps:
    story: Callable
    images: Callable
    voice: Callable
    render: Callable
    publish: Callable


def real_deps(env: dict) -> Deps:
    cf_account = (env.get("CF_ACCOUNT_ID") or "").strip() or None
    cf_token = (env.get("CF_AI_TOKEN") or "").strip() or None
    return Deps(
        story=lambda cfg, recent, key: story.generate(cfg, recent, key),
        images=lambda st, style, outdir, seed, key, max_pictures=MAX_PICTURES, on_picture=None: images.fetch_all(
            st, style, outdir, seed, key=key, cf_account=cf_account, cf_token=cf_token,
            max_pictures=max_pictures, on_picture=on_picture),
        voice=lambda st, cfg, outdir, key: voice.synthesize(st, cfg, outdir, key),
        render=lambda imgs, audio, ass, out: render.render(imgs, audio, ass, out),
        publish=lambda page_id, token, video, desc: publish.publish_reel(page_id, token, video, desc),
    )


def _need(env: dict, name: str) -> str:
    value = (env.get(name) or "").strip()
    if not value:
        raise SetupError(f"Missing secret {name}. Add it in GitHub: Settings > Secrets and variables > Actions.")
    return value


def description(st: dict, cfg: dict) -> str:
    return f"{st['hook']}\n\n{st['caption']}\n\n{cfg['hashtags']}\n\nFictional story."


def _load_usage(path: Path, today: str) -> int:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    return int(data.get("pictures", 0)) if data.get("date") == today else 0


def _save_usage(path: Path, today: str, pictures: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"date": today, "pictures": pictures}), encoding="utf-8")


def run(page: str, dry_run: bool, root: Path, env: dict, deps: Deps, today: str | None = None) -> Path:
    root = Path(root)
    today = today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    cfg = config.load_page(page, root)
    gemini_key = _need(env, "GEMINI_API_KEY")
    if not dry_run:  # fail before spending minutes if posting can't work
        page_id, token = _need(env, cfg["secret_page_id"]), _need(env, cfg["secret_token"])
    pol_key = (env.get("POLLINATIONS_KEY") or "").strip() or None

    use_cf = bool((env.get("CF_ACCOUNT_ID") or "").strip() and (env.get("CF_AI_TOKEN") or "").strip())
    usage_path = root / "history" / "cf_usage.json"
    used = _load_usage(usage_path, today) if use_cf else 0
    left = DAILY_PICTURE_BUDGET - used
    if use_cf and left < MIN_PICTURES:
        raise SetupError(f"Cloudflare picture budget for today is used up ({used}/{DAILY_PICTURE_BUDGET}). "
                         f"Skipping this video to stay inside the free quota; it resets at 07:00 WIB.")
    max_pictures = min(MAX_PICTURES, left) if use_cf else MAX_PICTURES

    hist_path = root / "history" / f"{page}.json"
    recent = history.load(hist_path)
    work = root / "out" / page
    work.mkdir(parents=True, exist_ok=True)

    print(f"[1/5] Writing story for {cfg['display_name']}...", flush=True)
    st = deps.story(cfg, recent, gemini_key)
    print(f"      Title: {st['title']} ({len(st['scenes'])} scenes)", flush=True)
    src = "Cloudflare" if env.get("CF_ACCOUNT_ID") and env.get("CF_AI_TOKEN") else "Pollinations (slow free tier)"
    print(f"[2/5] Making pictures with {src}...", flush=True)
    counter = {"n": 0}

    def count():
        counter["n"] += 1
        if use_cf:
            _save_usage(usage_path, today, used + counter["n"])

    pics = deps.images(st, cfg["image_style"], work, random.randint(1, 10**9), pol_key,
                       max_pictures=max_pictures, on_picture=count)
    print(f"      {len(set(pics))} pictures; Cloudflare budget today: "
          f"{used + counter['n']}/{DAILY_PICTURE_BUDGET}", flush=True)
    print("[3/5] Recording narration...", flush=True)
    audio = deps.voice(st, cfg, work, gemini_key)
    print("[4/5] Rendering video...", flush=True)
    ass = subtitles.build_ass([s["narration"] for s in st["scenes"]], [d for _, d in audio],
                              page=cfg["display_name"], title=st["title"], label="Fictional story",
                              accent=cfg.get("accent", subtitles.DEFAULT_ACCENT))
    video = deps.render(pics, audio, ass, work / f"{page}.mp4")

    if dry_run:
        print(f"[5/5] Dry run: not posting. Video saved: {video}", flush=True)
    else:
        print("[5/5] Posting Reel to Facebook...", flush=True)
        vid = deps.publish(page_id, token, video, description(st, cfg))
        print(f"      Posted! video_id={vid}", flush=True)

    history.save(hist_path, history.add(recent, st["title"]))
    return video


def _summary(text: str) -> None:
    """Also show the outcome on the GitHub run's Summary page."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n")


def cli(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Make one story Reel")
    ap.add_argument("--page", required=True, choices=["karma", "kindness"])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    try:
        video = run(a.page, a.dry_run, root, env, real_deps(env))
    except Exception as e:  # one clear line in the Actions log and on the Summary page
        msg = f"FAILED: {type(e).__name__}: {e}"
        print(msg, file=sys.stderr)
        _summary(f"### ❌ {a.page}\n\n```\n{msg}\n```")
        return 1
    _summary(f"### ✅ {a.page}: {'test video ready (see Artifacts)' if a.dry_run else 'Reel posted'}\n\n{video.name}")
    return 0


if __name__ == "__main__":
    sys.exit(cli())
