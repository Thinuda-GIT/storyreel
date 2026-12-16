"""Reading and checking ``story.yaml``.

Errors point at the line in the file, so people can fix them without reading Python.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import MarkedYAMLError

Motion = Literal["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down", "none"]
MOTIONS: tuple[str, ...] = ("zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down", "none")

#: Reading speed used to guess how long a scene lasts when no duration or voice-over is given.
CHARS_PER_SECOND = 15.0
MIN_SCENE_SECONDS = 2.0

_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


class StoryError(Exception):
    """A problem in a story file, with the file and line it was found at."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = list(problems)
        super().__init__("\n".join(self.problems))


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Scene(_Model):
    """One picture on screen, with the words said or shown over it."""

    image: str
    text: str = ""
    duration: float | None = Field(default=None, gt=0, le=600)
    motion: Motion = "zoom_in"


class Outro(_Model):
    """A closing card, such as "Follow for part 2"."""

    text: str
    duration: float = Field(default=2.0, gt=0, le=60)
    image: str | None = None


class Captions(_Model):
    """How the words appear on screen."""

    mode: Literal["words", "lines", "none"] = "words"
    size: int = Field(default=72, ge=12, le=300)
    color: str = "#FFFFFF"
    highlight: str = "#FFD400"
    outline: int = Field(default=6, ge=0, le=40)
    position: Literal["lower", "middle", "upper"] = "lower"
    max_lines: int = Field(default=2, ge=1, le=4)

    @field_validator("color", "highlight")
    @classmethod
    def _hex(cls, v: str) -> str:
        if not _COLOR.match(v):
            raise ValueError('use a colour like "#FFD400" (with the # and in quotes)')
        return v


class Meta(_Model):
    """Text for the upload pages of each platform."""

    title: str | None = None
    description: str = ""
    hashtags: list[str] = Field(default_factory=list)


class Story(_Model):
    """The whole ``story.yaml`` file."""

    title: str
    resolution: str = "1080x1920"
    fps: int = Field(default=30, ge=12, le=60)
    font: str | None = None
    voiceover: str | None = None
    music: str | None = None
    music_volume: float = Field(default=0.15, ge=0, le=1)
    transition: float = Field(default=0.5, ge=0, le=2)
    captions: Captions = Field(default_factory=Captions)
    scenes: list[Scene] = Field(min_length=1)
    outro: Outro | None = None
    meta: Meta = Field(default_factory=Meta)

    @field_validator("resolution")
    @classmethod
    def _resolution(cls, v: str) -> str:
        m = re.fullmatch(r"(\d+)x(\d+)", v.replace(" ", ""))
        if not m:
            raise ValueError('use width x height, such as "1080x1920"')
        w, h = int(m[1]), int(m[2])
        if not (240 <= w <= 4320 and 240 <= h <= 4320):
            raise ValueError("width and height must each be between 240 and 4320")
        if w % 2 or h % 2:
            raise ValueError("width and height must be even numbers")
        return f"{w}x{h}"

    @property
    def size(self) -> tuple[int, int]:
        """Width and height in pixels."""
        w, h = self.resolution.split("x")
        return int(w), int(h)


@dataclass
class Project:
    """A story and the folder its files are in. All paths here are absolute."""

    story: Story
    path: Path
    root: Path
    images: list[Path]
    font: Path
    voiceover: Path | None
    music: Path | None
    outro_image: Path | None

    def durations(self) -> list[float] | None:
        """Scene lengths from the file, or None when any scene has no duration."""
        values = [s.duration for s in self.story.scenes]
        if any(v is None for v in values):
            return None
        return [float(v) for v in values if v is not None]


def bundled_font() -> Path:
    """Noto Sans Sinhala Bold, which also covers English. It ships with storyreel."""
    return Path(str(resources.files("storyreel") / "fonts" / "NotoSansSinhala-Bold.ttf"))


def estimate_duration(text: str) -> float:
    """A comfortable reading time for a caption, in seconds."""
    return round(max(MIN_SCENE_SECONDS, len(text.strip()) / CHARS_PER_SECOND + 1.0), 2)


def _yaml() -> YAML:
    y = YAML()
    y.preserve_quotes = True
    return y


def _line_of(data: Any, loc: Sequence[int | str]) -> int | None:
    """The 1-based line of the deepest part of ``loc`` that exists in the YAML."""
    line: int | None = None
    node = data
    for part in loc:
        if isinstance(node, CommentedMap) and part in node:
            line = node.lc.key(part)[0] + 1
            node = node[part]
        elif isinstance(node, CommentedSeq) and isinstance(part, int) and 0 <= part < len(node):
            line = node.lc.item(part)[0] + 1
            node = node[part]
        else:
            break
    return line


def _where(loc: Sequence[int | str]) -> str:
    out = ""
    for part in loc:
        out += f"[{part + 1}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out.replace("scenes[", "scene [")


def _message(err: dict[str, Any]) -> str:
    kind = err["type"]
    if kind == "extra_forbidden":
        return "is not a setting storyreel knows. Check the spelling; the README lists every setting."
    if kind == "missing":
        return "is required."
    if kind == "too_short" and err["loc"] == ("scenes",):
        return "needs at least one scene."
    msg = str(err["msg"])
    if msg.startswith("Value error, "):
        msg = msg[len("Value error, ") :]
    return msg[0].lower() + msg[1:] + ("" if msg.endswith(".") else ".")


def parse(text: str, name: str = "story.yaml") -> tuple[Story, Any]:
    """Parse and check story text. Returns the story and the raw YAML (for line numbers)."""
    try:
        data = _yaml().load(text)
    except MarkedYAMLError as e:
        line = e.problem_mark.line + 1 if e.problem_mark else "?"
        raise StoryError(
            [f"{name}:{line}: the file is not valid YAML ({e.problem}). Check indentation and quotes."]
        ) from None
    if not isinstance(data, dict):
        raise StoryError([f"{name}: expected settings such as 'title:' and 'scenes:', found none."])
    try:
        return Story.model_validate(data), data
    except ValidationError as e:
        problems = []
        for err in e.errors():
            loc = tuple(err["loc"])
            line = _line_of(data, loc)
            prefix = f"{name}:{line}" if line else name
            problems.append(f"{prefix}: {_where(loc)} {_message(dict(err))}")
        raise StoryError(problems) from None


def load(path: str | Path) -> Project:
    """Load a story file and check that every file it names exists."""
    path = Path(path).resolve()
    if path.is_dir():
        path = path / "story.yaml"
    if not path.is_file():
        raise StoryError([f"{path}: file not found. Run 'storyreel init my-video' to make an example."])
    text = path.read_text(encoding="utf-8-sig")
    story, data = parse(text, path.name)
    root = path.parent
    problems: list[str] = []

    def need(value: str | None, loc: tuple[int | str, ...], what: str) -> Path | None:
        if value is None:
            return None
        p = (root / value).expanduser()
        if not p.is_file():
            line = _line_of(data, loc)
            problems.append(f"{path.name}:{line}: {what} '{value}' was not found (looked in {root}).")
        return p

    images = [need(s.image, ("scenes", i, "image"), "image") for i, s in enumerate(story.scenes)]
    font = need(story.font, ("font",), "font") or bundled_font()
    voice = need(story.voiceover, ("voiceover",), "voice-over")
    music = need(story.music, ("music",), "music")
    outro_image = need(story.outro.image, ("outro", "image"), "image") if story.outro else None
    if problems:
        raise StoryError(problems)
    return Project(
        story=story,
        path=path,
        root=root,
        images=[p for p in images if p is not None],
        font=font,
        voiceover=voice,
        music=music,
        outro_image=outro_image,
    )


def check_transition(durations: Sequence[float], transition: float) -> None:
    """Every scene must last longer than the crossfade into it."""
    problems = [
        f"scene [{i + 1}] lasts {d:g} s, which is not longer than the {transition:g} s transition. "
        "Make the scene longer or the transition shorter."
        for i, d in enumerate(durations)
        if transition > 0 and d <= transition
    ]
    if problems:
        raise StoryError(problems)


def write_durations(path: Path, durations: Sequence[float]) -> None:
    """Save scene durations into a story file, keeping its comments and layout."""
    y = _yaml()
    y.width = 4096
    y.indent(mapping=2, sequence=4, offset=2)
    with path.open(encoding="utf-8-sig") as f:
        data = y.load(f)
    for scene, d in zip(data["scenes"], durations, strict=True):
        value = round(float(d), 2)
        if "duration" in scene:
            scene["duration"] = value
        else:
            keys = list(scene.keys())
            at = keys.index("text") + 1 if "text" in keys else len(keys)
            scene.insert(at, "duration", value)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        y.dump(data, f)


def total_seconds(durations: Sequence[float], outro: Outro | None) -> float:
    """Length of the finished video."""
    return math.fsum(durations) + (outro.duration if outro else 0.0)
