"""Caption layout, timing, pictures and subtitle files.

Text is laid out with Pillow. With libraqm (included in Pillow's wheels) complex scripts such
as Sinhala and Tamil are shaped correctly; without it storyreel warns.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

from .config import Captions
from .ffmpeg import concat_path

#: Parts of a vertical video that the platforms cover with their buttons and titles.
SAFE_TOP = 0.12
SAFE_BOTTOM = 0.20
#: Share of the width a caption line may use.
LINE_WIDTH = 0.84

Measure = Callable[[str], float]


@dataclass(frozen=True)
class Word:
    """A word and when it is spoken."""

    text: str
    start: float
    end: float


@dataclass(frozen=True)
class Page:
    """Up to ``max_lines`` lines of text shown together."""

    lines: tuple[tuple[str, ...], ...]
    start: float
    end: float
    words: tuple[Word, ...] = field(default=())
    outro: bool = False

    @property
    def text(self) -> str:
        """The page as plain text, one line per caption line."""
        return "\n".join(" ".join(line) for line in self.lines)


def has_raqm() -> bool:
    """Whether Pillow can shape complex scripts."""
    return bool(features.check("raqm"))


RAQM_WARNING = (
    "Pillow on this computer cannot shape complex scripts (libraqm is missing), so Sinhala or "
    "Tamil captions may show broken letters. Reinstall Pillow from PyPI: pip install --force-reinstall pillow"
)


@lru_cache(maxsize=16)
def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    """A font at a pixel size, using complex text layout when available."""
    engine = ImageFont.Layout.RAQM if has_raqm() else ImageFont.Layout.BASIC
    return ImageFont.truetype(path, size, layout_engine=engine)


def wrap(words: Sequence[str], measure: Measure, max_width: float) -> list[list[str]]:
    """Break words into lines no wider than ``max_width``. A word wider than that gets its own line."""
    lines: list[list[str]] = []
    line: list[str] = []
    for word in words:
        if line and measure(" ".join([*line, word])) > max_width:
            lines.append(line)
            line = []
        line.append(word)
    if line:
        lines.append(line)
    return lines


def paginate(text: str, measure: Measure, max_width: float, max_lines: int) -> list[list[list[str]]]:
    """Split text into pages of at most ``max_lines`` lines, starting a page at each new line."""
    pages: list[list[list[str]]] = []
    for paragraph in text.splitlines():
        lines = wrap(paragraph.split(), measure, max_width)
        pages += [lines[i : i + max_lines] for i in range(0, len(lines), max_lines)]
    return pages


def _weight(word: str) -> float:
    # Longer words take longer to say; every word also has a small fixed cost.
    return len(word) + 2.0


def time_pages(pages: Sequence[Sequence[Sequence[str]]], start: float, end: float) -> list[Page]:
    """Share the time from ``start`` to ``end`` between pages and words by their length."""
    words = [w for page in pages for line in page for w in line]
    total = math.fsum(_weight(w) for w in words)
    if not words or end <= start:
        return []
    out: list[Page] = []
    t = start
    for page in pages:
        timed: list[Word] = []
        page_start = t
        for line in page:
            for w in line:
                d = (end - start) * _weight(w) / total
                timed.append(Word(w, round(t, 3), round(t + d, 3)))
                t += d
        lines = tuple(tuple(line) for line in page)
        out.append(Page(lines, round(page_start, 3), round(t, 3), tuple(timed)))
    # Avoid a tiny gap at the end from rounding.
    last = out[-1]
    out[-1] = Page(last.lines, last.start, round(end, 3), last.words)
    return out


@dataclass(frozen=True)
class Segment:
    """Text shown from ``start`` to ``end`` on screen."""

    text: str
    start: float
    end: float


def timeline(segments: Sequence[Segment], measure: Measure, max_width: float, max_lines: int) -> list[Page]:
    """Pages for every scene's text, in order."""
    pages: list[Page] = []
    for seg in segments:
        if not seg.text.strip():
            continue
        layout = paginate(seg.text, measure, max_width, max_lines)
        pages += time_pages(layout, seg.start, seg.end)
    return pages


def _rgba(hex_color: str) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    alpha = int(h[6:8], 16) if len(h) == 8 else 255
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha


class Renderer:
    """Draws caption pages as transparent pictures the size of the video."""

    def __init__(self, style: Captions, font: Path, width: int, height: int) -> None:
        self.style = style
        self.width = width
        self.height = height
        scale = width / 1080
        self.size = max(8, round(style.size * scale))
        self.outline = round(style.outline * scale)
        self.font = load_font(str(font), self.size)
        self.outro_font = load_font(str(font), round(self.size * 1.25))
        self.max_width = width * LINE_WIDTH

    def measure(self, text: str) -> float:
        """Width of text in pixels."""
        return float(self.font.getlength(text))

    def measure_outro(self, text: str) -> float:
        """Width of outro text in pixels."""
        return float(self.outro_font.getlength(text))

    def _block_top(self, block_height: float, outro: bool) -> float:
        if outro or self.style.position == "middle":
            return (self.height - block_height) / 2
        if self.style.position == "upper":
            return self.height * SAFE_TOP + self.size * 0.4
        return self.height * (1 - SAFE_BOTTOM) - block_height - self.size * 0.4

    def draw(self, page: Page, highlight: int | None = None) -> Image.Image:
        """The page as an RGBA picture. ``highlight`` is the index of the word being spoken."""
        font = self.outro_font if page.outro else self.font
        ascent, descent = font.getmetrics()
        line_height = (ascent + descent) * 1.12
        top = self._block_top(line_height * len(page.lines), page.outro)
        color = _rgba(self.style.color)
        accent = _rgba(self.style.highlight)

        text_layer = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        shadow = Image.new("L", (self.width, self.height), 0)
        d_text = ImageDraw.Draw(text_layer)
        d_shadow = ImageDraw.Draw(shadow)
        offset = max(1, round(self.size * 0.06))
        index = 0
        for row, words in enumerate(page.lines):
            y = top + row * line_height
            line_width = font.getlength(" ".join(words))
            x0 = (self.width - line_width) / 2
            for i, word in enumerate(words):
                x = x0 + (font.getlength(" ".join(words[:i]) + " ") if i else 0)
                fill = accent if highlight is not None and index == highlight else color
                d_shadow.text((x, y + offset), word, font=font, fill=170, stroke_width=self.outline)
                d_text.text(
                    (x, y),
                    word,
                    font=font,
                    fill=fill,
                    stroke_width=self.outline,
                    stroke_fill=(0, 0, 0, 255),
                )
                index += 1
        shadow = shadow.filter(ImageFilter.GaussianBlur(max(1, self.size * 0.08)))
        out = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        out.putalpha(shadow)
        return Image.alpha_composite(out, text_layer)


@dataclass(frozen=True)
class Frame:
    """A caption picture and how long it stays on screen."""

    path: Path
    start: float
    end: float


def render_frames(pages: Sequence[Page], renderer: Renderer, mode: str, folder: Path) -> list[Frame]:
    """Write every caption picture to ``folder``. In "words" mode each word gets a highlighted picture."""
    folder.mkdir(parents=True, exist_ok=True)
    frames: list[Frame] = []
    for p, page in enumerate(pages):
        if mode == "words" and page.words and not page.outro:
            for w, word in enumerate(page.words):
                path = folder / f"cap_{p:04d}_{w:03d}.png"
                renderer.draw(page, highlight=w).save(path, compress_level=1)
                end = page.words[w + 1].start if w + 1 < len(page.words) else page.end
                frames.append(Frame(path, word.start, end))
        else:
            path = folder / f"cap_{p:04d}.png"
            renderer.draw(page).save(path, compress_level=1)
            frames.append(Frame(path, page.start, page.end))
    return frames


def concat_list(frames: Sequence[Frame], blank: Path, total: float) -> str:
    """An ffmpeg concat list that shows each caption at its time and nothing in between."""
    lines = ["ffconcat version 1.0"]
    t = 0.0
    last = blank
    for f in sorted(frames, key=lambda f: f.start):
        start = max(f.start, t)
        if start - t > 1e-3:
            lines += [f"file {concat_path(blank)}", f"duration {start - t:.3f}"]
        end = min(f.end, total)
        if end - start > 1e-3:
            lines += [f"file {concat_path(f.path)}", f"duration {end - start:.3f}"]
            t = end
            last = f.path
    if total - t > 1e-3:
        lines += [f"file {concat_path(blank)}", f"duration {total - t:.3f}"]
        last = blank
    # The concat demuxer ignores the last duration unless the last file is listed again.
    lines.append(f"file {concat_path(last)}")
    return "\n".join(lines) + "\n"


def blank_frame(path: Path, width: int, height: int) -> Path:
    """A fully transparent picture for the moments with no caption."""
    Image.new("RGBA", (width, height), (0, 0, 0, 0)).save(path)
    return path


def _clock(seconds: float, sep: str) -> str:
    ms = round(seconds * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def to_srt(pages: Sequence[Page]) -> str:
    """SubRip subtitles, one cue per caption page."""
    cues = [f"{i}\n{_clock(p.start, ',')} --> {_clock(p.end, ',')}\n{p.text}\n" for i, p in enumerate(pages, start=1)]
    return "\n".join(cues)


def to_vtt(pages: Sequence[Page]) -> str:
    """WebVTT subtitles, one cue per caption page."""

    def clean(text: str) -> str:
        return text.replace("-->", "\u2192").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    cues = [f"{_clock(p.start, '.')} --> {_clock(p.end, '.')}\n{clean(p.text)}\n" for p in pages]
    return "WEBVTT\n\n" + "\n".join(cues)
