import re

from storystudio import subtitles


def test_chunks_of_four_words():
    assert subtitles.chunks("one two three four five six") == ["one two three four", "five six"]


def _times(ass):
    out = []
    for line in ass.splitlines():
        if line.startswith("Dialogue:"):
            parts = line.split(",", 9)
            out.append((parts[1], parts[2]))
    return out


def _sec(t):
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def test_ass_times_cover_total_duration():
    ass = subtitles.build_ass(["Hello there my good friend.", "Bye now."], [2.0, 1.5])
    times = _times(ass)
    assert len(times) == 3
    assert _sec(times[0][0]) == 0
    assert abs(_sec(times[-1][1]) - 3.5) < 0.02
    for (s1, e1), (s2, _) in zip(times, times[1:]):
        assert abs(_sec(e1) - _sec(s2)) < 0.02
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass


def test_escape_braces_and_backslash():
    out = subtitles.escape("a {b} c\\N d\ne")
    assert "{" not in out and "}" not in out and "\\N" not in out and "\n" not in out
    assert out.startswith("a ") and "b" in out


def test_build_ass_escapes_dialogue_text():
    ass = subtitles.build_ass(["{\\b1}bold"], [1.0])
    dialogue = [l for l in ass.splitlines() if l.startswith("Dialogue:")][0]
    assert "{\\b1}" not in dialogue
