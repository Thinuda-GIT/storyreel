from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from storyreel import captions, text
from storyreel.captions import Page, Segment
from storyreel.config import Captions, bundled_font


def measure(text: str) -> float:
    return float(len(text))


def test_wrap_fills_lines_and_keeps_long_words() -> None:
    assert captions.wrap(["aa", "bb", "cc", "dd"], measure, 5) == [["aa", "bb"], ["cc", "dd"]]
    assert captions.wrap(["abcdefgh", "x"], measure, 5) == [["abcdefgh"], ["x"]]
    assert captions.wrap([], measure, 5) == []


def test_paginate_starts_a_page_at_new_lines() -> None:
    pages = captions.paginate("one two three four five\nsix", measure, 9, 2)
    assert pages == [[["one", "two"], ["three"]], [["four", "five"]], [["six"]]]


def test_time_pages_shares_time_by_word_length() -> None:
    pages = captions.time_pages([[["a", "bbbb"]], [["cc"]]], 1.0, 4.0)
    assert [p.start for p in pages] == [1.0, pytest.approx(1 + 3 * 9 / 13, abs=1e-3)]
    assert pages[-1].end == 4.0
    words = [w for p in pages for w in p.words]
    assert [w.text for w in words] == ["a", "bbbb", "cc"]
    # "bbbb" (weight 6) gets twice the time of "a" (weight 3).
    assert words[1].end - words[1].start == pytest.approx(2 * (words[0].end - words[0].start), abs=3e-3)
    assert captions.time_pages([], 0, 1) == []


def test_timeline_skips_empty_text() -> None:
    pages = captions.timeline([Segment("", 0, 1), Segment("hi there", 1, 2)], measure, 20, 2)
    assert len(pages) == 1 and pages[0].text == "hi there" and pages[0].start == 1.0


def test_page_text() -> None:
    assert Page((("a", "b"), ("c",)), 0, 1).text == "a b\nc"


def test_srt_and_vtt() -> None:
    pages = [Page((("Hello",), ("<world> & -->",)), 0.0, 1.5), Page((("Bye",),), 3661.25, 3662.0)]
    srt = captions.to_srt(pages)
    assert srt.startswith("1\n00:00:00,000 --> 00:00:01,500\nHello\n<world> & -->\n")
    assert "2\n01:01:01,250 --> 01:01:02,000\nBye\n" in srt
    vtt = captions.to_vtt(pages)
    assert vtt.startswith("WEBVTT\n\n00:00:00.000 --> 00:00:01.500\n")
    assert "&lt;world&gt; &amp; \u2192" in vtt


@pytest.fixture
def renderer() -> captions.Renderer:
    return captions.Renderer(Captions(), bundled_font(), 540, 960)


def opaque_rows(im: Image.Image) -> tuple[int, int]:
    box = im.getchannel("A").point(lambda a: 255 if a > 200 else 0).getbbox()
    assert box is not None
    return box[1], box[3]


def test_lower_captions_stay_inside_the_safe_area(renderer: captions.Renderer) -> None:
    page = Page((("Long", "ago,", "a", "king"), ("built", "a", "fortress")), 0, 1)
    top, bottom = opaque_rows(renderer.draw(page))
    assert top > 960 * captions.SAFE_TOP
    assert bottom < 960 * (1 - captions.SAFE_BOTTOM)


@pytest.mark.parametrize("position", ["upper", "middle"])
def test_other_positions(position: str) -> None:
    r = captions.Renderer(Captions(position=position), bundled_font(), 540, 960)  # type: ignore[arg-type]
    top, bottom = opaque_rows(r.draw(Page((("Hi",),), 0, 1)))
    assert top > 960 * captions.SAFE_TOP and bottom < 960 * (1 - captions.SAFE_BOTTOM)
    if position == "upper":
        assert bottom < 480


def test_highlighted_word_uses_the_highlight_colour(renderer: captions.Renderer) -> None:
    page = Page((("one", "two"),), 0, 1)
    plain = renderer.draw(page)
    lit = renderer.draw(page, highlight=0)
    colours = lit.getcolors(1 << 20) or []
    yellow = [c for _, c in colours if c[0] > 200 and c[1] > 180 and c[2] < 60 and c[3] == 255]
    assert yellow and plain.tobytes() != lit.tobytes()


def test_sinhala_is_shaped(renderer: captions.Renderer) -> None:
    # With shaping, the conjunct "ශ්‍රී" is narrower than its letters drawn one by one.
    word = "\u0dc1\u0dca\u200d\u0dbb\u0dd3"
    whole = renderer.measure(word)
    parts = sum(renderer.measure(ch) for ch in word)
    assert whole < parts


def test_paint_keeps_the_colour_at_soft_edges() -> None:
    mask = Image.new("L", (3, 1), 0)
    mask.putpixel((1, 0), 128)
    mask.putpixel((2, 0), 255)
    layer = captions._paint(mask, (250, 200, 10, 128))
    assert [layer.getpixel((x, 0)) for x in range(3)] == [(250, 200, 10, 0), (250, 200, 10, 64), (250, 200, 10, 128)]


def test_no_outline() -> None:
    r = captions.Renderer(Captions(outline=0), bundled_font(), 540, 960)
    im = r.draw(Page((("Hi",),), 0, 1))
    assert im.getchannel("R").getextrema()[1] == 255


def test_captions_do_not_use_pillow_text(monkeypatch: pytest.MonkeyPatch) -> None:
    # Pillow joins Sinhala letters only with libraqm and FriBiDi, which its Windows and macOS wheels lack.
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("Pillow's text drawing was used")

    monkeypatch.setattr(ImageFont, "truetype", refuse)
    monkeypatch.setattr(ImageDraw.ImageDraw, "text", refuse)
    text.load_font.cache_clear()
    r = captions.Renderer(Captions(), bundled_font(), 540, 960)
    assert r.draw(Page(((text.SINHALA_SAMPLE, "Hi"),), 0, 1), highlight=0).getbbox()


def test_render_frames_and_concat_list(tmp_path: Path, renderer: captions.Renderer) -> None:
    pages = [*captions.time_pages([[["one", "two"]]], 0.5, 2.5), Page((("Bye",),), 3.0, 4.0, outro=True)]
    frames = captions.render_frames(pages, renderer, "words", tmp_path / "c")
    assert [f.path.name for f in frames] == ["cap_0000_000.png", "cap_0000_001.png", "cap_0001.png"]
    assert frames[0].end == frames[1].start
    blank = captions.blank_frame(tmp_path / "blank.png", 540, 960)
    listing = captions.concat_list(frames, blank, 5.0)
    lines = listing.splitlines()
    assert lines[0] == "ffconcat version 1.0"
    durations = [float(x.split()[1]) for x in lines if x.startswith("duration")]
    assert sum(durations) == pytest.approx(5.0)
    assert lines[1].endswith("blank.png'") and lines[2] == "duration 0.500"
    assert lines[-1] == lines[-3]  # the last file is listed twice
    lines_mode = captions.render_frames(pages, renderer, "lines", tmp_path / "d")
    assert len(lines_mode) == 2


def test_concat_list_ends_on_a_caption(tmp_path: Path) -> None:
    frame = captions.Frame(tmp_path / "a.png", 0.0, 2.0)
    listing = captions.concat_list([frame], tmp_path / "blank.png", 2.0)
    assert listing.splitlines()[-1].endswith("a.png'")
