"""``storyreel init``: a small example project to start from."""

from __future__ import annotations

import math
from importlib import resources
from pathlib import Path

from PIL import Image, ImageDraw

from .config import parse

LANGUAGES = ("en", "si")

# Three times of day for the three sample pictures: sky top, sky bottom, sea, land, light.
_SCENES = [
    ((35, 52, 110), (233, 140, 92), (31, 70, 112), (40, 48, 62), (255, 214, 140)),
    ((18, 22, 38), (64, 74, 110), (22, 34, 56), (24, 26, 36), (255, 244, 200)),
    ((120, 186, 235), (250, 222, 170), (46, 120, 160), (70, 92, 70), (255, 236, 160)),
]


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    r, g, bl = (round(x + (y - x) * t) for x, y in zip(a, b, strict=True))
    return r, g, bl


def picture(index: int, width: int = 1200, height: int = 2000) -> Image.Image:
    """A simple lighthouse scene, so the example renders without any files of your own."""
    sky_top, sky_low, sea, land, light = _SCENES[index % len(_SCENES)]
    im = Image.new("RGB", (width, height))
    d = ImageDraw.Draw(im)
    horizon = int(height * 0.62)
    for y in range(horizon):
        d.line([(0, y), (width, y)], fill=_mix(sky_top, sky_low, y / horizon))
    for y in range(horizon, height):
        d.line([(0, y), (width, y)], fill=_mix(sea, (8, 14, 26), (y - horizon) / (height - horizon)))
    # Moon or sun.
    cx, cy, r = int(width * 0.74), int(height * 0.1), int(width * 0.09)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=light)
    # Cliff and lighthouse.
    cliff = [(0, horizon - 120), (int(width * 0.46), horizon - 40), (int(width * 0.6), height), (0, height)]
    d.polygon(cliff, fill=land)
    base_x, base_y, tower_h = int(width * 0.22), horizon - 100, int(height * 0.3)
    tower = [
        (base_x - 70, base_y),
        (base_x + 70, base_y),
        (base_x + 45, base_y - tower_h),
        (base_x - 45, base_y - tower_h),
    ]
    d.polygon(tower, fill=(236, 232, 224))
    for k in range(1, 4):
        y = base_y - tower_h * k // 4
        d.rectangle([base_x - 66, y - 18, base_x + 66, y + 18], fill=(196, 64, 60))
    top = base_y - tower_h
    d.rectangle([base_x - 40, top - 70, base_x + 40, top], fill=light if index != 1 else (60, 60, 70))
    d.polygon([(base_x - 55, top - 70), (base_x + 55, top - 70), (base_x, top - 130)], fill=(60, 40, 40))
    if index != 1:
        # The beam of light.
        d.polygon([(base_x + 40, top - 50), (width, top - 220), (width, top + 90)], fill=_mix(light, sky_low, 0.55))
    # Small boats.
    for k in range(3):
        bx = int(width * (0.62 + 0.12 * k))
        by = horizon + 80 + 60 * k + int(20 * math.sin(k + index))
        d.polygon([(bx - 50, by), (bx + 50, by), (bx + 30, by + 26), (bx - 30, by + 26)], fill=(20, 24, 30))
        d.polygon([(bx, by - 90), (bx, by - 4), (bx + 44, by - 4)], fill=(240, 240, 236))
    return im


def create(folder: Path, lang: str = "en", force: bool = False) -> list[Path]:
    """Make an example project in ``folder``. Refuses to overwrite files unless ``force``."""
    if lang not in LANGUAGES:
        raise ValueError(f"language must be one of {', '.join(LANGUAGES)}")
    templates = resources.files("storyreel") / "templates"
    story_text = (templates / f"story.{lang}.yaml").read_text(encoding="utf-8")
    story, _ = parse(story_text)
    files: dict[Path, bytes | Image.Image] = {
        folder / "story.yaml": story_text.encode("utf-8"),
        folder / "README.md": (templates / "README.md").read_text(encoding="utf-8").format(title=story.title).encode(),
    }
    for i in range(len(story.scenes)):
        files[folder / "img" / f"{i + 1:02d}.png"] = picture(i)
    existing = [p for p in files if p.exists()]
    if existing and not force:
        names = ", ".join(str(p) for p in existing)
        raise FileExistsError(f"{names} already exists. Use another folder, or --force to replace.")
    (folder / "img").mkdir(parents=True, exist_ok=True)
    (folder / "audio").mkdir(exist_ok=True)
    for path, content in files.items():
        if isinstance(content, Image.Image):
            content.save(path, optimize=False)
        else:
            path.write_bytes(content)
    return list(files)
