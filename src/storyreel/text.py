"""Shaping and drawing text with HarfBuzz and FreeType.

Pillow joins the letters of scripts such as Sinhala and Tamil only when libraqm and FriBiDi are
installed, and its Windows and macOS wheels do not include FriBiDi. So storyreel shapes text itself
with HarfBuzz and draws the glyphs with FreeType. Both come as wheels for every system, and the
captions look the same everywhere.
"""

from __future__ import annotations

import ctypes
import math
from dataclasses import dataclass
from functools import lru_cache

import freetype
import uharfbuzz as hb
from PIL import Image, ImageChops

#: Glyphs are placed on a grid of this many steps per pixel.
SUBPIXEL = 4
_STEP = 64 // SUBPIXEL
_LOAD = freetype.FT_LOAD_NO_HINTING | freetype.FT_LOAD_NO_BITMAP


def versions() -> str:
    """The HarfBuzz and FreeType versions in use."""
    major, minor, patch = freetype.version()
    return f"HarfBuzz {hb.version_string()}, FreeType {major}.{minor}.{patch}"


@dataclass(frozen=True)
class Glyph:
    """A glyph and where it goes, in pixels from the start of the text. ``y`` points up."""

    id: int
    x: float
    y: float


@dataclass(frozen=True)
class _Bitmap:
    image: Image.Image
    left: int
    top: int


def _split(value: float) -> tuple[int, int]:
    """A position as whole pixels and a fraction in 26.6 units, on the subpixel grid."""
    whole = math.floor(value)
    frac = round((value - whole) * SUBPIXEL) * _STEP
    if frac == 64:
        return whole + 1, 0
    return whole, frac


class Font:
    """A font file at a pixel size."""

    def __init__(self, path: str, size: int) -> None:
        self.size = size
        self._hb = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
        self._hb.scale = (size * 64, size * 64)
        self._ft = freetype.Face(path)
        self._ft.set_pixel_sizes(0, size)
        metrics = self._ft.size
        #: Pixels from the top of the line to the baseline, and from the baseline to the bottom.
        self.ascent = metrics.ascender / 64
        self.descent = -metrics.descender / 64
        self._bitmaps: dict[tuple[int, int, int, int], _Bitmap | None] = {}
        self._strokers: dict[int, freetype.Stroker] = {}

    def shape(self, text: str) -> tuple[list[Glyph], float]:
        """The glyphs for ``text`` and its width in pixels."""
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self._hb, buf)
        glyphs: list[Glyph] = []
        x = y = 0
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions, strict=True):
            glyphs.append(Glyph(info.codepoint, (x + pos.x_offset) / 64, (y + pos.y_offset) / 64))
            x += pos.x_advance
            y += pos.y_advance
        return glyphs, x / 64

    def length(self, text: str) -> float:
        """Width of ``text`` in pixels."""
        return self.shape(text)[1]

    def _stroker(self, radius: int) -> freetype.Stroker:
        if radius not in self._strokers:
            stroker = freetype.Stroker()
            stroker.set(radius * 64, freetype.FT_STROKER_LINECAP_ROUND, freetype.FT_STROKER_LINEJOIN_ROUND, 0)
            self._strokers[radius] = stroker
        return self._strokers[radius]

    def _bitmap(self, glyph_id: int, fx: int, fy: int, stroke: int) -> _Bitmap | None:
        key = (glyph_id, fx, fy, stroke)
        if key not in self._bitmaps:
            self._ft.load_glyph(glyph_id, _LOAD)
            glyph = self._ft.glyph.get_glyph()
            if stroke and glyph.format == freetype.FT_GLYPH_FORMAT_OUTLINE:
                glyph.stroke(self._stroker(stroke), destroy=True)
            drawn = glyph.to_bitmap(freetype.FT_RENDER_MODE_NORMAL, freetype.FT_Vector(fx, fy), destroy=True)
            bitmap = drawn.bitmap
            image = None
            if bitmap.width and bitmap.rows:
                data = ctypes.string_at(bitmap._FT_Bitmap.buffer, bitmap.pitch * bitmap.rows)
                image = Image.frombytes("L", (bitmap.width, bitmap.rows), data, "raw", "L", bitmap.pitch)
            # ``glyph`` owns the bitmap memory, so the pixels were copied out above.
            self._bitmaps[key] = _Bitmap(image, drawn.left, drawn.top) if image else None
        return self._bitmaps[key]

    def draw(self, mask: Image.Image, xy: tuple[float, float], text: str, stroke: int = 0) -> None:
        """Draw ``text`` onto an "L" mask with the top of its line at ``xy``.

        With ``stroke`` the letters are grown by that many pixels, for an outline.
        """
        glyphs, _ = self.shape(text)
        baseline = xy[1] + self.ascent
        for g in glyphs:
            ix, fx = _split(xy[0] + g.x)
            # FreeType's y axis points up, so round the baseline down the page and lift the glyph.
            iy = math.ceil(baseline - g.y)
            lift = (iy - (baseline - g.y)) * 64
            fy = round(lift / _STEP) * _STEP
            if fy == 64:
                iy, fy = iy - 1, 0
            bm = self._bitmap(g.id, fx, fy, stroke)
            if bm is None:
                continue
            box = (ix + bm.left, iy - bm.top)
            region = mask.crop((*box, box[0] + bm.image.width, box[1] + bm.image.height))
            mask.paste(ImageChops.lighter(region, bm.image), box)


@lru_cache(maxsize=16)
def load_font(path: str, size: int) -> Font:
    """A font at a pixel size, kept for reuse."""
    return Font(path, size)


#: "ශ්‍රී" (Sri), a conjunct that is narrower than its letters drawn one by one.
SINHALA_SAMPLE = "\u0dc1\u0dca\u200d\u0dbb\u0dd3"


def joins_letters(path: str) -> bool:
    """Whether the font at ``path`` joins the letters of Sinhala text, as a quick self-test."""
    font = load_font(path, 48)
    return font.length(SINHALA_SAMPLE) < sum(font.length(ch) for ch in SINHALA_SAMPLE)
