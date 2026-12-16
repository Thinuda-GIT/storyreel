from __future__ import annotations

from pathlib import Path

import pytest

from storyreel import config
from storyreel.config import StoryError

from .conftest import write_story

MINIMAL = """title: Test
scenes:
  - image: img/01.png
    text: Hello there
"""


def test_example_project_loads(project: Path) -> None:
    p = config.load(project)
    assert p.story.title == "The Lighthouse Keeper"
    assert p.story.size == (1080, 1920)
    assert [i.name for i in p.images] == ["01.png", "02.png", "03.png"]
    assert p.font == config.bundled_font()
    assert p.font.is_file()
    assert p.durations() == [4.5, 3.5, 4.0]
    assert p.story.outro is not None and p.story.outro.duration == 2


def test_folder_means_story_yaml_inside(project: Path) -> None:
    assert config.load(project.parent).path == project


def test_defaults(tmp_path: Path) -> None:
    p = config.load(write_story(tmp_path, MINIMAL))
    s = p.story
    assert (s.fps, s.transition, s.music_volume) == (30, 0.5, 0.15)
    assert s.captions.mode == "words" and s.captions.position == "lower"
    assert s.scenes[0].motion == "zoom_in"
    assert p.durations() is None
    assert p.voiceover is None and p.music is None


def problems(tmp_path: Path, text: str) -> list[str]:
    with pytest.raises(StoryError) as e:
        config.load(write_story(tmp_path, text))
    return e.value.problems


def test_unknown_setting_points_at_its_line(tmp_path: Path) -> None:
    text = MINIMAL + "musik: song.mp3\n"
    [msg] = problems(tmp_path, text)
    assert msg.startswith("story.yaml:5: musik is not a setting")


def test_bad_motion_names_the_scene_and_line(tmp_path: Path) -> None:
    text = MINIMAL + "    motion: spin\n"
    [msg] = problems(tmp_path, text)
    assert msg.startswith("story.yaml:5: scene [1].motion input should be 'zoom_in'")


def test_several_problems_are_all_reported(tmp_path: Path) -> None:
    text = "title: T\nresolution: 1081x1920\nfps: 200\ncaptions:\n  color: red\nscenes: []\n"
    found = problems(tmp_path, text)
    assert any("resolution" in p and "even" in p for p in found)
    assert any(p.startswith("story.yaml:3: fps") for p in found)
    assert any("captions.color" in p and "#FFD400" in p for p in found)
    assert any("needs at least one scene" in p for p in found)


@pytest.mark.parametrize(
    ("value", "message"),
    [("big", "width x height"), ("100x1920", "between 240 and 4320")],
)
def test_resolution_checks(tmp_path: Path, value: str, message: str) -> None:
    [msg] = problems(tmp_path, f"title: T\nresolution: {value}\n" + MINIMAL.split("\n", 1)[1])
    assert message in msg


def test_missing_title_is_required(tmp_path: Path) -> None:
    [msg] = problems(tmp_path, MINIMAL.replace("title: Test\n", ""))
    assert msg == "story.yaml: title is required."


def test_missing_files_are_listed_with_lines(tmp_path: Path) -> None:
    text = MINIMAL + "voiceover: audio/none.wav\nfont: nope.ttf\n"
    text = text.replace("img/01.png", "img/missing.png")
    found = problems(tmp_path, text)
    assert len(found) == 3
    assert found[0].startswith("story.yaml:3: image 'img/missing.png' was not found")
    assert any(p.startswith("story.yaml:6: font 'nope.ttf'") for p in found)
    assert any(p.startswith("story.yaml:5: voice-over 'audio/none.wav'") for p in found)


def test_broken_yaml(tmp_path: Path) -> None:
    [msg] = problems(tmp_path, 'title: "unclosed\nscenes:\n')
    assert "not valid YAML" in msg


def test_not_a_mapping(tmp_path: Path) -> None:
    [msg] = problems(tmp_path, "- just\n- a list\n")
    assert "expected settings" in msg


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(StoryError, match="storyreel init"):
        config.load(tmp_path / "nothing.yaml")


def test_estimate_duration() -> None:
    assert config.estimate_duration("") == config.MIN_SCENE_SECONDS
    assert config.estimate_duration("x" * 150) == 11.0


def test_check_transition() -> None:
    config.check_transition([1.0, 2.0], 0.5)
    config.check_transition([0.2], 0)
    with pytest.raises(StoryError, match=r"scene \[2\] lasts 0.4 s"):
        config.check_transition([1.0, 0.4], 0.5)


def test_write_durations_keeps_comments_and_layout(project: Path) -> None:
    original = project.read_text(encoding="utf-8")
    without = "\n".join(line for line in original.splitlines() if not line.strip().startswith("duration: 4"))
    without = without.replace("    duration: 3.5\n", "")
    project.write_text(without + "\n", encoding="utf-8")
    config.write_durations(project, [1.234, 2.0, 3.456])
    text = project.read_text(encoding="utf-8")
    assert "# storyreel story file" in text
    assert "  - image: img/01.png" in text
    assert config.load(project).durations() == [1.23, 2.0, 3.46]
    # The outro keeps its own duration.
    assert "  duration: 2\n" in text


def test_total_seconds() -> None:
    assert config.total_seconds([1.0, 2.5], None) == 3.5
    assert config.total_seconds([1.0], config.Outro(text="Bye", duration=2)) == 3.0
