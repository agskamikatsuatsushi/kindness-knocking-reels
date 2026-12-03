# Story Studio Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A GitHub Actions bot that writes an English fiction story, makes images + narration, renders a 60–90 s vertical Reel and posts it to one of two Facebook Pages.

**Architecture:** Plain Python package `storystudio/` (one module per stage) driven by `python -m storystudio.main --page <name> [--dry-run]`. HTTP calls go through injectable functions so every stage is unit-tested offline. A Cloudflare Worker cron fires `workflow_dispatch` per page.

**Tech Stack:** Python 3.11+, `requests`, `pytest`, ffmpeg (libass, zoompan), Gemini Interactions API (REST), Pollinations image API, Facebook Graph Reels API, Cloudflare Workers (JS).

**Spec:** `docs/superpowers/specs/2026-12-03-story-studio-design.md`

## Global Constraints

- Cost Rp0; no SDKs needing billing. Only deps: `requests` (+ `pytest` for tests), `edge-tts` optional fallback.
- Gemini: `POST https://generativelanguage.googleapis.com/v1beta/interactions`, header `x-goog-api-key`. Text model default `gemini-3.8-flash`; TTS model default `gemini-3.8-flash-tts`; both overridable via env `GEMINI_TEXT_MODEL`, `GEMINI_TTS_MODEL`.
- TTS request: `response_format: {"type":"audio"}`, `generation_config.speech_config: [{"voice": <voice>}]`; audio = base64 in `steps[type=model_output].content[type=audio].data` (last one), WAV 24 kHz mono 16-bit.
- Text output = concatenated `text` of `content[type=text]` in `model_output` steps.
- Images 1080×1920. Anonymous: `https://image.pollinations.ai/prompt/{urlenc}?width=1080&height=1920&seed={seed}&nologo=true&model=flux`; with `POLLINATIONS_KEY`: `https://gen.pollinations.ai/image/{urlenc}?width=1080&height=1920&seed={seed}&model=flux&key={key}`. Wait 16 s between anonymous requests; 3 tries.
- Reels: `POST graph.facebook.com/v25.0/{page_id}/video_reels upload_phase=start` → `POST rupload.facebook.com/video-upload/v25.0/{video_id}` (headers `Authorization: OAuth <token>`, `offset: 0`, `file_size`) → `POST .../video_reels upload_phase=finish&video_state=PUBLISHED&description=…`.
- Every video: label "Fictional story" on screen and in description. Scenes 8–12. History keeps 60 titles.
- Secrets: `GEMINI_API_KEY`, `POLLINATIONS_KEY` (optional), `FB_PAGE_ID_KARMA`, `FB_TOKEN_KARMA`, `FB_PAGE_ID_KINDNESS`, `FB_TOKEN_KINDNESS`.
- Schedule WIB: karma 00:30, 06:30, 09:30; kindness 01:30, 07:30, 20:30 (UTC: 17:30, 23:30, 02:30 / 18:30, 00:30, 13:30).
- Any stage failure → non-zero exit, nothing posted.

## Review Focus

- Gemini returns JSON wrapped in ```json fences or with prose around it → parser still extracts the object.
- Story with <8 or >12 scenes, or a title already in history → rejected and regenerated (max 3 tries).
- Pollinations returns HTTP 200 but non-image body (HTML/JSON error) → treated as failure and retried.
- Narration text with ASS-special chars (`{`, `}`, `\`, newlines) → subtitles render literally, not as override codes.
- Graph API returns `{"error":…}` with HTTP 200/400 at any phase → raise with the Facebook message; never reports success.

---

### Task 1: Gemini client + config + history

**Files:** Create `storystudio/__init__.py`, `storystudio/gemini.py`, `storystudio/config.py`, `storystudio/history.py`, `pages/karma.json`, `pages/kindness.json`, `requirements.txt`, `tests/test_gemini.py`, `tests/test_history.py`

**Interfaces — Produces:**
- `gemini.extract_text(resp: dict) -> str`, `gemini.extract_audio(resp: dict) -> bytes` (raises `GeminiError` if missing)
- `gemini.generate_text(prompt: str, api_key: str, model: str|None=None, post=requests.post) -> str`
- `gemini.tts(text: str, voice: str, style: str, api_key: str, model: str|None=None, post=requests.post) -> bytes`
- `config.load_page(name: str, root: Path) -> dict` keys: `name, display_name, niche_prompt, image_style, voice, voice_style, hashtags, secret_page_id, secret_token`
- `history.load(path) -> list[str]`, `history.add(titles, title, keep=60) -> list[str]`, `history.save(path, titles)`

- [ ] Test `test_extract_text_joins_model_output`, `test_extract_audio_takes_last_audio_block`, `test_extract_audio_missing_raises`, `test_generate_text_sends_model_and_key` (fake `post` captures url/headers/json), `test_history_keeps_last_60`, `test_history_missing_file_is_empty`.
- [ ] Run → fail. Implement. Run `pytest -q` → pass. Commit.

### Task 2: Story generation

**Files:** Create `storystudio/story.py`, `tests/test_story.py`

**Interfaces — Consumes:** `gemini.generate_text`, page config. **Produces:**
- `story.build_prompt(cfg: dict, recent_titles: list[str]) -> str`
- `story.parse(text: str) -> dict` keys `title, hook, characters: [{name, look}], scenes: [{narration, image_prompt}], caption`; raises `StoryError` on bad shape or scene count outside 8–12.
- `story.generate(cfg, recent_titles, api_key, gen=gemini.generate_text, tries=3) -> dict` (rejects titles in history, case-insensitive)

- [ ] Tests: `test_parse_strips_code_fences`, `test_parse_finds_object_inside_prose`, `test_parse_rejects_7_scenes`, `test_generate_retries_on_duplicate_title`, `test_prompt_lists_recent_titles_and_fiction_rule`.
- [ ] fail → implement → pass → commit.

### Task 3: Images

**Files:** Create `storystudio/images.py`, `tests/test_images.py`

**Interfaces — Produces:**
- `images.full_prompt(scene_prompt, characters, style) -> str` (style + every character's `name: look` + scene)
- `images.image_url(prompt, seed, key=None) -> str`
- `images.fetch_all(story, style, outdir: Path, seed: int, key=None, get=requests.get, sleep=time.sleep) -> list[Path]`

- [ ] Tests: `test_full_prompt_includes_all_character_looks`, `test_url_anonymous_vs_key`, `test_fetch_retries_on_non_image_body` (content-type text/html then image/jpeg), `test_fetch_sleeps_16s_between_anonymous_requests`.
- [ ] fail → implement → pass → commit.

### Task 4: Voice + subtitles

**Files:** Create `storystudio/voice.py`, `storystudio/subtitles.py`, `tests/test_voice.py`, `tests/test_subtitles.py`

**Interfaces — Produces:**
- `voice.synthesize(story, cfg, outdir, api_key, tts=gemini.tts) -> list[tuple[Path, float]]` (wav path, seconds via `wave`)
- `subtitles.chunks(text, size=4) -> list[str]`
- `subtitles.build_ass(narrations: list[str], durations: list[float]) -> str` (1080×1920, bold 72 px white, black outline 6, centred at ~62% height; chunk times proportional to chunk char length within its scene)
- `subtitles.escape(text) -> str`

- [ ] Tests: `test_chunks_of_four_words`, `test_ass_times_cover_total_duration`, `test_escape_braces_and_backslash`, `test_synthesize_returns_durations` (fake tts returns a 1.5 s silent wav).
- [ ] fail → implement → pass → commit.

### Task 5: Render

**Files:** Create `storystudio/render.py`, `tests/test_render.py`

**Interfaces — Produces:** `render.render(images: list[Path], audio: list[tuple[Path,float]], ass_text: str, label: str, watermark: str, out: Path, run=subprocess.run) -> Path` — per-scene zoompan clip (25 fps, zoom 1.0→1.12), concat, audio concat, burn ASS, drawtext label top "Fictional story" + watermark bottom; H.264 yuv420p, AAC, `-preset veryfast`, `+faststart`.

- [ ] Test `test_render_produces_playable_mp4` (real ffmpeg, 2 generated solid-colour images, 2 × 1 s sine wavs; ffprobe duration ≈ 2 s ±0.3, size 1080×1920).
- [ ] fail → implement → pass → commit.

### Task 6: Publish

**Files:** Create `storystudio/publish.py`, `tests/test_publish.py`

**Interfaces — Produces:** `publish.publish_reel(page_id, token, video: Path, description: str, post=requests.post) -> str` (video_id); `publish.FacebookError`.

- [ ] Tests: `test_three_phases_in_order` (start, rupload with headers, finish with PUBLISHED + description), `test_error_payload_raises_with_message`.
- [ ] fail → implement → pass → commit.

### Task 7: Pipeline CLI + workflow + Cloudflare cron + setup guide

**Files:** Create `storystudio/main.py`, `tests/test_main.py`, `.github/workflows/make-reel.yml`, `cloudflare/worker.js`, `cloudflare/wrangler.toml`, `PANDUAN.md`

**Interfaces — Consumes:** all above. **Produces:** `main.run(page, dry_run, root, env, deps) -> Path` and CLI `python -m storystudio.main --page karma|kindness [--dry-run]`; description = `hook + caption + hashtags + "\n\nFictional story."`.

- [ ] Test `test_dry_run_does_not_publish_and_updates_history` and `test_missing_secret_fails_fast` with fake deps.
- [ ] Workflow: `workflow_dispatch` inputs `page` (choice) and `dry_run` (boolean); ubuntu-latest; apt ffmpeg + fonts-dejavu; pip install; run; upload `out/*.mp4` artifact (retention 1 day) when dry run; commit `history/` with `[skip ci]`; `concurrency: reel-${{ inputs.page }}`; timeout 30 min.
- [ ] Worker: `scheduled(event)` maps `event.cron` → page, POSTs `https://api.github.com/repos/{OWNER}/{REPO}/actions/workflows/make-reel.yml/dispatches` with `{"ref":"main","inputs":{"page":…,"dry_run":"false"}}`, header `Authorization: Bearer ${env.GH_TOKEN}`, `User-Agent: story-studio`. wrangler.toml lists the 6 UTC crons.
- [ ] `PANDUAN.md`: Indonesian click-by-click setup (repo upload, secrets, first dry run, Cloudflare).
- [ ] Run full `pytest -q` → all pass. Commit.
