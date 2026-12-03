from storystudio import subtitles


def _events(ass, style=None, layer=None):
    out = []
    for line in ass.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        parts = line[len("Dialogue: "):].split(",", 9)
        if style and parts[3] != style:
            continue
        if layer is not None and parts[0] != str(layer):
            continue
        out.append(parts)
    return out


def _sec(t):
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def test_chunks_of_five_words():
    assert subtitles.chunks("one two three four five six") == ["one two three four five", "six"]


def test_caption_lines_cover_total_duration():
    ass = subtitles.build_ass(["Hello there my good old friend.", "Bye now."], [2.0, 1.5])
    base = _events(ass, style="Main", layer=0)
    assert len(base) == 3
    assert _sec(base[0][1]) == 0
    assert abs(_sec(base[-1][2]) - 3.5) < 0.02
    for a, b in zip(base, base[1:]):
        assert abs(_sec(a[2]) - _sec(b[1])) < 0.02
    assert "PlayResX: 1080" in ass and "PlayResY: 1920" in ass


def test_captions_keep_normal_case():
    ass = subtitles.build_ass(["My sister laughed."], [1.0])
    assert "My sister laughed." in _events(ass, style="Main", layer=0)[0][9]


def test_each_word_gets_its_own_highlight_moment():
    ass = subtitles.build_ass(["one two three"], [1.5])
    hi = _events(ass, style="Active", layer=1)
    assert len(hi) == 3
    assert abs(_sec(hi[-1][2]) - 1.5) < 0.02
    visible = "{\\1a&H00&\\3a&H00&}"
    assert hi[0][9].index(visible) < hi[0][9].index("one")
    assert hi[1][9].index(visible) < hi[1][9].index("two") and hi[1][9].index(visible) > hi[1][9].index("one")


def test_no_yellow_text():
    ass = subtitles.build_ass(["My sister laughed at me."], [1.0], page="P", title="T")
    assert "&H0000D7FF" not in ass


def test_header_has_page_tag_title_and_fiction_label():
    ass = subtitles.build_ass(["a b"], [2.0], page="Karma Came Knocking",
                              title="The Thanksgiving Seat", label="Fictional story")
    tag, title, label = (_events(ass, style=s)[0] for s in ("Tag", "Title", "Label"))
    assert "KARMA CAME KNOCKING" in tag[9]
    assert "The Thanksgiving Seat" in title[9]
    assert "FICTIONAL STORY" in label[9]
    for e in (tag, title, label):
        assert _sec(e[1]) == 0 and abs(_sec(e[2]) - 2.0) < 0.02


def test_escape_braces_and_backslash():
    out = subtitles.escape("a {b} c\\N d\ne")
    assert "{" not in out and "}" not in out and "\\N" not in out and "\n" not in out


def test_build_ass_escapes_dialogue_text():
    ass = subtitles.build_ass(["{\\b1}bold"], [1.0], title="{x}")
    for e in _events(ass, style="Main") + _events(ass, style="Title"):
        assert "{\\b1}" not in e[9] and "{x}" not in e[9]
