"""Posts a finished MP4 as a Reel on a Facebook Page (Reels Publishing API)."""
from pathlib import Path

import requests

API = "v26.0"
GRAPH = f"https://graph.facebook.com/{API}"
RUPLOAD = f"https://rupload.facebook.com/video-upload/{API}"


class FacebookError(RuntimeError):
    pass


def _check(r, step: str) -> dict:
    try:
        data = r.json()
    except ValueError:
        raise FacebookError(f"Facebook {step}: HTTP {r.status_code} {r.text[:300]}")
    if r.status_code >= 400 or "error" in data:
        msg = (data.get("error") or {}).get("message", str(data)[:300])
        raise FacebookError(f"Facebook {step}: {msg}")
    return data


def publish_reel(page_id: str, token: str, video: Path, description: str, post=requests.post) -> str:
    video = Path(video)
    start = _check(post(f"{GRAPH}/{page_id}/video_reels",
                        json={"upload_phase": "start", "access_token": token}, timeout=60), "start")
    video_id = start.get("video_id")
    if not video_id:
        raise FacebookError(f"Facebook start: no video_id in {start}")

    body = video.read_bytes()
    up = _check(post(f"{RUPLOAD}/{video_id}",
                     headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(body))},
                     data=body, timeout=600), "upload")
    if not up.get("success"):
        raise FacebookError(f"Facebook upload: {up}")

    done = _check(post(f"{GRAPH}/{page_id}/video_reels", params={
        "access_token": token, "video_id": video_id, "upload_phase": "finish",
        "video_state": "PUBLISHED", "description": description, "is_ai_generated": "true",
    }, timeout=120), "finish")
    if not done.get("success"):
        raise FacebookError(f"Facebook finish: {done}")
    return video_id
