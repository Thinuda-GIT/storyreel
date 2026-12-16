from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from storyreel import sample

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg is not installed",
)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """The English example project, in a temporary folder. Returns its story file."""
    sample.create(tmp_path / "p")
    return tmp_path / "p" / "story.yaml"


def write_story(folder: Path, text: str, images: int = 1) -> Path:
    """A story file plus solid-colour pictures img/01.png, img/02.png and so on."""
    from PIL import Image

    (folder / "img").mkdir(parents=True, exist_ok=True)
    for i in range(images):
        Image.new("RGB", (64, 96), (40 * i, 80, 160)).save(folder / "img" / f"{i + 1:02d}.png")
    path = folder / "story.yaml"
    path.write_text(text, encoding="utf-8")
    return path
