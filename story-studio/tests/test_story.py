import json
import pytest

from storystudio import story

CFG = {"display_name": "Karma Came Knocking", "niche_prompt": "family drama with karma"}


def _story(n=9, title="The Will"):
    return {
        "title": title,
        "hook": "My sister laughed at Dad's funeral.",
        "characters": [{"name": "Emma", "look": "32, red hair, green sweater"}],
        "scenes": [{"narration": f"Line {i}.", "image_prompt": f"Emma scene {i}"} for i in range(n)],
        "caption": "Would you forgive her?",
    }


def test_parse_strips_code_fences():
    text = "```json\n" + json.dumps(_story()) + "\n```"
    assert story.parse(text)["title"] == "The Will"


def test_parse_finds_object_inside_prose():
    text = "Sure! Here it is:\n" + json.dumps(_story()) + "\nHope you like it."
    assert len(story.parse(text)["scenes"]) == 9


def test_parse_rejects_7_scenes():
    with pytest.raises(story.StoryError):
        story.parse(json.dumps(_story(n=7)))


def test_parse_rejects_missing_characters():
    s = _story()
    s["characters"] = []
    with pytest.raises(story.StoryError):
        story.parse(json.dumps(s))


def test_generate_retries_on_duplicate_title():
    outputs = [json.dumps(_story(title="the will")), json.dumps(_story(title="New One"))]
    calls = []

    def gen(prompt, api_key):
        calls.append(prompt)
        return outputs.pop(0)

    s = story.generate(CFG, ["The Will"], "K", gen=gen)
    assert s["title"] == "New One" and len(calls) == 2


def test_generate_gives_up_after_tries():
    def gen(prompt, api_key):
        return "not json at all"

    with pytest.raises(story.StoryError):
        story.generate(CFG, [], "K", gen=gen, tries=2)


def test_prompt_lists_recent_titles_and_fiction_rule():
    p = story.build_prompt(CFG, ["Old Title A", "Old Title B"])
    assert "Old Title A" in p and "Old Title B" in p
    assert "fiction" in p.lower()
    assert "family drama with karma" in p



def test_prompt_does_not_ask_for_keywords():
    assert "keywords" not in story.build_prompt(CFG, [])
