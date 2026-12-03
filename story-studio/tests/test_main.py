import json
from pathlib import Path

import pytest

from storystudio import main

ROOT = Path(__file__).resolve().parents[1]

STORY = {"title": "New Title", "hook": "Hook line.", "caption": "What would you do?",
         "characters": [{"name": "A", "look": "b"}],
         "scenes": [{"narration": "n", "image_prompt": "p"}] * 8}


def _deps(published):
    return main.Deps(
        story=lambda cfg, recent, key: STORY,
        images=lambda story, style, outdir, seed, key: [outdir / f"{i}.jpg" for i in range(8)],
        voice=lambda story, cfg, outdir, key: [(outdir / f"{i}.wav", 8.0) for i in range(8)],
        render=lambda imgs, audio, ass, out: out,
        publish=lambda page_id, token, video, desc: published.append((page_id, token, desc)) or "V9",
    )


def _root(tmp_path):
    (tmp_path / "pages").mkdir()
    for n in ("karma", "kindness"):
        (tmp_path / "pages" / f"{n}.json").write_text((ROOT / "pages" / f"{n}.json").read_text())
    return tmp_path


def test_dry_run_does_not_publish_and_updates_history(tmp_path):
    root, published = _root(tmp_path), []
    env = {"GEMINI_API_KEY": "G"}
    out = main.run("karma", True, root, env, _deps(published))
    assert published == []
    assert out.name.endswith(".mp4")
    assert json.loads((root / "history" / "karma.json").read_text()) == ["New Title"]


def test_publish_uses_page_secrets_and_description(tmp_path):
    root, published = _root(tmp_path), []
    env = {"GEMINI_API_KEY": "G", "FB_PAGE_ID_KARMA": "P", "FB_TOKEN_KARMA": "T"}
    main.run("karma", False, root, env, _deps(published))
    page_id, token, desc = published[0]
    assert (page_id, token) == ("P", "T")
    assert desc.startswith("Hook line.") and "What would you do?" in desc
    assert "#karma" in desc and desc.rstrip().endswith("Fictional story.")


def test_missing_secret_fails_fast(tmp_path):
    root, published = _root(tmp_path), []
    with pytest.raises(main.SetupError, match="FB_TOKEN_KINDNESS"):
        main.run("kindness", False, root, {"GEMINI_API_KEY": "G", "FB_PAGE_ID_KINDNESS": "P"},
                 _deps(published))
    assert not (root / "history" / "kindness.json").exists()


def test_real_deps_pass_cloudflare_credentials(monkeypatch):
    seen = {}
    monkeypatch.setattr(main.images, "fetch_all", lambda *a, **kw: seen.update(kw) or [])
    deps = main.real_deps({"CF_ACCOUNT_ID": "ACC", "CF_AI_TOKEN": "TOK"})
    deps.images({"scenes": []}, "s", Path("."), 1, None)
    assert seen["cf_account"] == "ACC" and seen["cf_token"] == "TOK"



def test_overlay_shows_page_title_and_fiction_label(tmp_path):
    root, published, seen = _root(tmp_path), [], {}
    deps = _deps(published)
    deps.render = lambda imgs, audio, ass, out: seen.setdefault("ass", ass) and out
    main.run("karma", True, root, {"GEMINI_API_KEY": "G"}, deps)
    assert "KARMA CAME KNOCKING" in seen["ass"] and "New Title" in seen["ass"]
    assert "FICTIONAL STORY" in seen["ass"] and "&H0000D7FF" not in seen["ass"]
