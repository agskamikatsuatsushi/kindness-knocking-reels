"""On-screen text (ASS format), styled like an explainer Reel:

- top-left: accent-coloured tag with the Page name, story title in a dark box under it
- top-right: accent-coloured "FICTIONAL STORY" tag
- bottom: caption in a dark box, normal case, ~5 words at a time; the word being
  spoken sits on an accent-coloured box (karaoke).
The accent colour comes from each Page's settings ("accent": "#RRGGBB").
"""
DEFAULT_ACCENT = "#2EC4E6"
DARK_TEXT = "&H00141414"
DARK_BOX = "&H001E1A1A"     # near-black, opaque (overlapping boxes stay even)
SHOW = "{\\1a&H00&\\3a&H00&}"
HIDE = "{\\1a&HFF&\\3a&HFF&}"

def ass_color(hex_rgb: str) -> str:
    """'#RRGGBB' -> ASS '&H00BBGGRR'."""
    h = hex_rgb.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()


HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,DejaVu Sans,54,&H00FFFFFF,&H00FFFFFF,{dark},&H00000000,-1,0,0,0,100,100,0,0,3,16,0,2,70,70,330,1
Style: Active,DejaVu Sans,54,{text},{text},{accent},&H00000000,-1,0,0,0,100,100,0,0,3,8,0,2,70,70,330,1
Style: Tag,DejaVu Sans Mono,28,{text},{text},{accent},&H00000000,-1,0,0,0,100,100,1,0,3,8,0,7,50,50,140,1
Style: Label,DejaVu Sans Mono,28,{text},{text},{accent},&H00000000,-1,0,0,0,100,100,1,0,3,8,0,9,50,50,140,1
Style: Title,DejaVu Sans,44,&H00FFFFFF,&H00FFFFFF,{dark},&H00000000,-1,0,0,0,100,100,0,0,3,12,0,7,50,330,200,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def chunks(text: str, size: int = 5) -> list[str]:
    words = text.split()
    return [" ".join(words[i:i + size]) for i in range(0, len(words), size)]


def escape(text: str) -> str:
    return (text.replace("\\", "/").replace("{", "(").replace("}", ")")
            .replace("\r", " ").replace("\n", " "))


def _ts(sec: float) -> str:
    cs = int(round(sec * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _event(layer: int, start: float, end: float, style: str, text: str) -> str:
    return f"Dialogue: {layer},{_ts(start)},{_ts(end)},{style},,0,0,0,,{text}\n"


def _active(words: list[str], i: int) -> str:
    return " ".join(f"{SHOW}{w}{HIDE}" if j == i else w for j, w in enumerate(words)).join([HIDE, ""])


def build_ass(narrations: list[str], durations: list[float], page: str = "", title: str = "",
              label: str = "Fictional story", accent: str = DEFAULT_ACCENT) -> str:
    lines = [HEADER.format(dark=DARK_BOX, accent=ass_color(accent or DEFAULT_ACCENT), text=DARK_TEXT)]
    total = sum(durations)
    if page:
        lines.append(_event(2, 0, total, "Tag", f" {escape(page).upper()} "))
    if title:
        lines.append(_event(2, 0, total, "Title", escape(title)))
    if label:
        lines.append(_event(2, 0, total, "Label", f" {escape(label).upper()} "))

    t = 0.0
    for text, dur in zip(narrations, durations):
        parts = chunks(escape(text)) or [""]
        weight = sum(len(p) for p in parts) or 1
        start = t
        for n, part in enumerate(parts):
            end = t + dur if n == len(parts) - 1 else start + dur * len(part) / weight
            words = part.split()
            lines.append(_event(0, start, end, "Main", " ".join(words)))
            w_total = sum(len(w) for w in words) or 1
            w_start = start
            for i, w in enumerate(words):
                w_end = end if i == len(words) - 1 else w_start + (end - start) * len(w) / w_total
                lines.append(_event(1, w_start, w_end, "Active", _active(words, i)))
                w_start = w_end
            start = end
        t += dur
    return "".join(lines)
