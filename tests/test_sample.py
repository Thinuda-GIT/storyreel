from __future__ import annotations

from pathlib import Path

import pytest

from storyreel import config, sample


@pytest.mark.parametrize("lang", sample.LANGUAGES)
def test_example_projects_are_valid(tmp_path: Path, lang: str) -> None:
    files = sample.create(tmp_path / lang, lang)
    assert {f.name for f in files} == {"story.yaml", "README.md", "01.png", "02.png", "03.png"}
    p = config.load(tmp_path / lang / "story.yaml")
    assert len(p.images) == 3
    assert (tmp_path / lang / "audio").is_dir()
    assert p.story.title in (tmp_path / lang / "README.md").read_text(encoding="utf-8")


def test_sinhala_example_uses_the_joiner(tmp_path: Path) -> None:
    sample.create(tmp_path, "si")
    text = (tmp_path / "story.yaml").read_text(encoding="utf-8")
    assert "\u0dca\u200d\u0dbb" in text  # ් + ZWJ + ර, the standard spelling of ්‍ර


def test_refuses_to_overwrite(tmp_path: Path) -> None:
    sample.create(tmp_path)
    with pytest.raises(FileExistsError, match="--force"):
        sample.create(tmp_path)
    sample.create(tmp_path, force=True)


def test_unknown_language(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="en, si"):
        sample.create(tmp_path, "fr")


def test_pictures_differ() -> None:
    a, b = sample.picture(0, 120, 200), sample.picture(1, 120, 200)
    assert a.size == (120, 200) and a.tobytes() != b.tobytes()
