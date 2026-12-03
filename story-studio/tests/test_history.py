from storystudio import history, config
from pathlib import Path


def test_history_keeps_last_60():
    titles = [f"t{i}" for i in range(60)]
    out = history.add(titles, "new")
    assert len(out) == 60 and out[-1] == "new" and out[0] == "t1"


def test_history_missing_file_is_empty(tmp_path):
    assert history.load(tmp_path / "nope.json") == []


def test_history_roundtrip(tmp_path):
    p = tmp_path / "h" / "karma.json"
    history.save(p, ["a", "b"])
    assert history.load(p) == ["a", "b"]


def test_load_page_has_required_keys():
    root = Path(__file__).resolve().parents[1]
    for name in ("karma", "kindness"):
        cfg = config.load_page(name, root)
        for k in ("name", "display_name", "niche_prompt", "image_style", "voice",
                  "voice_style", "hashtags", "secret_page_id", "secret_token"):
            assert cfg[k], (name, k)
