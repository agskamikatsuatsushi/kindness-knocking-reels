"""Asks Gemini for a new story and validates its shape."""
import json

from . import gemini


class StoryError(RuntimeError):
    pass


MIN_SCENES, MAX_SCENES = 8, 12

TEMPLATE = """You write viral short vertical-video stories for the Facebook Page "{page}".
Audience: American adults aged 35+. Language: simple, emotional American English.

Story brief: {niche}

Rules:
- This is FICTION. Invent all people and events. Never claim it is a true story, never use real people's names.
- The first sentence (the hook) must drop the viewer into the conflict immediately, in first person.
- Total narration 150-210 words (about 60-85 seconds read aloud).
- Split into {min_s}-{max_s} scenes. Each scene: 1-3 short sentences of narration.
- Keep it suitable for all audiences: no graphic violence, no sexual content, no crime how-to.
- End with a satisfying twist or reveal.
- Do NOT reuse any of these previous titles or their plots: {recent}

For images, describe each main character ONCE with a fixed look (age, hair, face, clothes) so every picture shows the same person.
Each image_prompt describes only what is visible in that scene (place, action, emotion), naming the characters.

Return ONLY a JSON object, no other text:
{{"title": "...", "hook": "...", "characters": [{{"name": "...", "look": "..."}}],
 "scenes": [{{"narration": "...", "image_prompt": "..."}}],
 "caption": "one or two engaging sentences ending with a question for the comments"}}
"""


def build_prompt(cfg: dict, recent_titles: list[str]) -> str:
    recent = "; ".join(recent_titles[-60:]) or "(none yet)"
    return TEMPLATE.format(page=cfg["display_name"], niche=cfg["niche_prompt"],
                           min_s=MIN_SCENES, max_s=MAX_SCENES, recent=recent)


def _json_object(text: str) -> dict:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise StoryError("No JSON object in Gemini reply")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as e:
        raise StoryError(f"Bad JSON from Gemini: {e}")


def _nonempty(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def parse(text: str) -> dict:
    s = _json_object(text)
    for key in ("title", "hook", "caption"):
        if not _nonempty(s.get(key)):
            raise StoryError(f"Story missing '{key}'")
    chars = s.get("characters")
    if not isinstance(chars, list) or not chars or not all(
            isinstance(c, dict) and _nonempty(c.get("name")) and _nonempty(c.get("look")) for c in chars):
        raise StoryError("Story needs characters with name and look")
    scenes = s.get("scenes")
    if not isinstance(scenes, list) or not MIN_SCENES <= len(scenes) <= MAX_SCENES:
        raise StoryError(f"Story needs {MIN_SCENES}-{MAX_SCENES} scenes")
    if not all(isinstance(x, dict) and _nonempty(x.get("narration")) and _nonempty(x.get("image_prompt"))
               for x in scenes):
        raise StoryError("Every scene needs narration and image_prompt")
    return s


def generate(cfg: dict, recent_titles: list[str], api_key: str, gen=gemini.generate_text,
             tries: int = 3) -> dict:
    seen = {t.strip().lower() for t in recent_titles}
    prompt = build_prompt(cfg, recent_titles)
    last = None
    for _ in range(tries):
        try:
            s = parse(gen(prompt, api_key))
        except StoryError as e:
            last = e
            continue
        if s["title"].strip().lower() in seen:
            last = StoryError(f"Duplicate title: {s['title']}")
            continue
        return s
    raise StoryError(f"Could not get a valid story after {tries} tries: {last}")
