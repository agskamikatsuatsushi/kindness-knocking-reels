from storystudio import images

STORY = {
    "characters": [{"name": "Emma", "look": "32, red hair"}, {"name": "Linda", "look": "60, gray bob"}],
    "scenes": [{"narration": "a", "image_prompt": "Emma cries"}, {"narration": "b", "image_prompt": "Linda smirks"}],
}


def test_full_prompt_includes_all_character_looks():
    p = images.full_prompt("Emma cries", STORY["characters"], "cinematic")
    assert "cinematic" in p and "Emma: 32, red hair" in p and "Linda: 60, gray bob" in p and "Emma cries" in p


def test_url_anonymous_vs_key():
    a = images.image_url("a cat & dog", 7)
    assert a.startswith("https://image.pollinations.ai/prompt/a%20cat%20%26%20dog?")
    assert "width=1080" in a and "height=1920" in a and "seed=7" in a and "nologo=true" in a
    k = images.image_url("a cat", 7, key="sk_1")
    assert k.startswith("https://gen.pollinations.ai/image/a%20cat?") and "key=sk_1" in k


class R:
    def __init__(self, ctype, body=b"x" * 5000, status=200):
        self.headers, self.content, self.status_code = {"content-type": ctype}, body, status


def test_fetch_retries_on_non_image_body(tmp_path):
    replies = [R("text/html"), R("image/jpeg"), R("image/jpeg")]
    sleeps = []
    out = images.fetch_all(STORY, "s", tmp_path, seed=1, get=lambda url, timeout: replies.pop(0),
                           sleep=sleeps.append)
    assert [p.name for p in out] == ["scene_00.jpg", "scene_01.jpg"]
    assert out[0].read_bytes() == b"x" * 5000


def test_fetch_sleeps_16s_between_anonymous_requests(tmp_path):
    sleeps = []
    images.fetch_all(STORY, "s", tmp_path, seed=1, get=lambda url, timeout: R("image/jpeg"),
                     sleep=sleeps.append)
    assert sleeps == [16]


def test_fetch_gives_up_after_3_tries(tmp_path):
    import pytest
    with pytest.raises(images.ImageError):
        images.fetch_all(STORY, "s", tmp_path, seed=1, get=lambda url, timeout: R("application/json"),
                         sleep=lambda s: None)
