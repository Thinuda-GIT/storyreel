from __future__ import annotations

import pytest
from PIL import Image, ImageFont, features

from storyreel import text
from storyreel.config import bundled_font

FONT = str(bundled_font())


@pytest.fixture
def font() -> text.Font:
    return text.load_font(FONT, 48)


def test_split_snaps_to_the_subpixel_grid() -> None:
    assert text._split(10.0) == (10, 0)
    assert text._split(10.26) == (10, 16)
    assert text._split(10.5) == (10, 32)
    assert text._split(10.99) == (11, 0)
    assert text._split(-0.25) == (-1, 48)


def test_latin_width_matches_pillow(font: text.Font) -> None:
    # Pillow's basic layout rounds each letter's width to whole pixels, so allow about half a pixel per letter.
    pillow = ImageFont.truetype(FONT, 48, layout_engine=ImageFont.Layout.BASIC)
    for sample in ("Long ago, a king", "Hi", "  spaced  "):
        assert font.length(sample) == pytest.approx(pillow.getlength(sample), abs=1 + len(sample) / 2)
    assert (font.ascent, font.descent) == pillow.getmetrics()
    if features.check("raqm"):
        shaped = ImageFont.truetype(FONT, 48, layout_engine=ImageFont.Layout.RAQM)
        assert font.length("Long ago, a king") == pytest.approx(shaped.getlength("Long ago, a king"), abs=0.01)


def test_sinhala_letters_join(font: text.Font) -> None:
    glyphs, width = font.shape(text.SINHALA_SAMPLE)
    assert width < sum(font.length(ch) for ch in text.SINHALA_SAMPLE)
    assert all(g.id != 0 for g in glyphs)  # no missing-glyph boxes
    assert text.joins_letters(FONT)
    # The vowel sign "ෙ" is written after its consonant but drawn before it.
    ko = font.shape("\u0d9a\u0ddc")[0]
    assert ko[0].id == font.shape("\u0dd9")[0][0].id


def test_draw_puts_letters_below_the_line_top(font: text.Font) -> None:
    mask = Image.new("L", (300, 100), 0)
    font.draw(mask, (10.0, 20.0), "Hx")
    box = mask.getbbox()
    assert box is not None
    left, top, right, bottom = box
    assert 10 <= left <= 16 and top >= 20 and bottom <= 20 + font.ascent + 1
    assert right == pytest.approx(10 + font.length("Hx"), abs=4)


def test_outline_grows_the_letters(font: text.Font) -> None:
    plain = Image.new("L", (300, 100), 0)
    thick = Image.new("L", (300, 100), 0)
    font.draw(plain, (20, 10), "o")
    font.draw(thick, (20, 10), "o", stroke=4)
    a, b = plain.getbbox(), thick.getbbox()
    assert a is not None and b is not None
    assert b[0] == pytest.approx(a[0] - 4, abs=1) and b[2] == pytest.approx(a[2] + 4, abs=1)


def test_subpixel_positions_move_the_letters(font: text.Font) -> None:
    def draw(x: float) -> bytes:
        mask = Image.new("L", (100, 80), 0)
        font.draw(mask, (x, 5.5), "l")
        return mask.tobytes()

    assert draw(10.0) != draw(10.5)
    assert draw(10.0) == draw(10.01)


def test_spaces_and_edges_are_safe(font: text.Font) -> None:
    mask = Image.new("L", (40, 40), 0)
    font.draw(mask, (-30, -30), "Wide text")
    font.draw(mask, (30, 30), "Wide text", stroke=3)
    font.draw(mask, (0, 0), "   ")
    assert mask.size == (40, 40)


def test_versions() -> None:
    assert text.versions().startswith("HarfBuzz ") and "FreeType 2." in text.versions()
