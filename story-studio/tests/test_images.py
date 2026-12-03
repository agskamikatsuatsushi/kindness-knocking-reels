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
    assert "width=432" in a and "height=768" in a and "seed=7" in a and "model=" not in a
    k = images.image_url("a cat", 7, key="sk_1")
    assert k.startswith("https://gen.pollinations.ai/image/a%20cat?") and "key=sk_1" in k


class R:
    def __init__(self, ctype, body=b"x" * 5000, status=200, headers=None):
        self.headers = {"content-type": ctype, **(headers or {})}
        self.content, self.status_code = body, status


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
    assert sleeps == [50]


def test_fetch_gives_up_after_3_tries(tmp_path):
    import pytest
    with pytest.raises(images.ImageError):
        images.fetch_all(STORY, "s", tmp_path, seed=1, get=lambda url, timeout: R("application/json"),
                         sleep=lambda s: None)


def test_pollinations_402_waits_retry_after(tmp_path):
    story = {"characters": STORY["characters"], "scenes": STORY["scenes"][:1]}
    replies = [R("application/json", status=402, headers={"retry-after": "30"}), R("image/jpeg")]
    sleeps = []
    images.fetch_all(story, "s", tmp_path, seed=1, get=lambda url, timeout: replies.pop(0),
                     sleep=sleeps.append)
    assert sleeps == [31]


class J:
    def __init__(self, data, status=200):
        self._d, self.status_code, self.text = data, status, str(data)

    def json(self):
        return self._d


def test_cloudflare_used_when_credentials_set(tmp_path):
    import base64
    img = base64.b64encode(b"y" * 5000).decode()
    calls, sleeps = [], []

    def post(url, headers=None, json=None, timeout=None):
        calls.append((url, headers, json))
        return J({"success": True, "result": {"image": img}})

    out = images.fetch_all(STORY, "cinematic", tmp_path, seed=5, cf_account="ACC", cf_token="TOK",
                           post=post, get=None, sleep=sleeps.append)
    assert [p.read_bytes() for p in out] == [b"y" * 5000] * 2
    url, headers, body = calls[0]
    assert url == "https://api.cloudflare.com/client/v4/accounts/ACC/ai/run/@cf/black-forest-labs/flux-1-schnell"
    assert headers["Authorization"] == "Bearer TOK"
    assert set(body) == {"prompt", "steps"}  # model rejects any other field (e.g. seed)
    assert body["steps"] == 8 and "cinematic" in body["prompt"]
    assert sleeps == []


def test_cloudflare_error_raises_after_3_tries(tmp_path):
    import pytest
    with pytest.raises(images.ImageError, match="daily free allocation"):
        images.fetch_all(STORY, "s", tmp_path, seed=1, cf_account="A", cf_token="T",
                         post=lambda url, **kw: J({"success": False, "errors": [
                             {"message": "daily free allocation used"}]}, status=429),
                         sleep=lambda s: None)


def test_cloudflare_bad_input_not_retried(tmp_path):
    import pytest
    calls = []

    def post(url, **kw):
        calls.append(1)
        return J({"success": False, "errors": [{"message": "AiError: Bad input"}]}, status=400)

    with pytest.raises(images.ImageError, match="Bad input"):
        images.fetch_all(STORY, "s", tmp_path, seed=1, cf_account="A", cf_token="T", post=post,
                         sleep=lambda s: None)
    assert len(calls) == 1
