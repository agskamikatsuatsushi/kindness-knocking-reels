import pytest

from storystudio import publish


class R:
    def __init__(self, data, status=200):
        self._d, self.status_code, self.text = data, status, str(data)

    def json(self):
        return self._d


def test_three_phases_in_order(tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"0123456789")
    calls = []

    def post(url, params=None, headers=None, data=None, json=None, timeout=None):
        calls.append(dict(url=url, params=params, headers=headers, data=data, json=json))
        if len(calls) == 1:
            return R({"video_id": "V1", "upload_url": "https://rupload.facebook.com/video-upload/V1"})
        return R({"success": True})

    vid = publish.publish_reel("P1", "TOK", video, "My story #tag", post=post)
    assert vid == "V1"
    start, upload, finish = calls
    assert start["url"] == "https://graph.facebook.com/v26.0/P1/video_reels"
    assert start["json"] == {"upload_phase": "start", "access_token": "TOK"}
    assert upload["url"] == "https://rupload.facebook.com/video-upload/v26.0/V1"
    assert upload["headers"] == {"Authorization": "OAuth TOK", "offset": "0", "file_size": "10"}
    assert upload["data"] == b"0123456789"
    assert finish["params"]["upload_phase"] == "finish"
    assert finish["params"]["video_state"] == "PUBLISHED"
    assert finish["params"]["video_id"] == "V1"
    assert finish["params"]["description"] == "My story #tag"
    assert finish["params"]["is_ai_generated"] == "true"


def test_error_payload_raises_with_message(tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")

    def post(url, **kw):
        return R({"error": {"message": "Invalid OAuth access token"}}, status=400)

    with pytest.raises(publish.FacebookError, match="Invalid OAuth"):
        publish.publish_reel("P1", "TOK", video, "d", post=post)


def test_upload_without_success_raises(tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x")
    replies = [R({"video_id": "V1"}), R({"success": False})]

    with pytest.raises(publish.FacebookError):
        publish.publish_reel("P1", "TOK", video, "d", post=lambda url, **kw: replies.pop(0))
