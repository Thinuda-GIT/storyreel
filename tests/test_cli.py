from __future__ import annotations

import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from storyreel import __version__, text
from storyreel.cli import app

from .conftest import needs_ffmpeg, write_story
from .test_render import STORY, tone

runner = CliRunner()


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0 and result.stdout.strip() == f"storyreel {__version__}"


def test_help_lists_commands() -> None:
    result = runner.invoke(app, ["--help"])
    for name in ("init", "render", "preview", "timing", "captions", "meta", "doctor"):
        assert name in result.stdout


def test_init_then_refuse_to_overwrite(tmp_path: Path) -> None:
    folder = tmp_path / "v"
    result = runner.invoke(app, ["init", str(folder), "--lang", "si"])
    assert result.exit_code == 0 and (folder / "story.yaml").is_file()
    again = runner.invoke(app, ["init", str(folder)])
    assert again.exit_code == 1 and "--force" in again.stderr


def test_story_errors_exit_2(tmp_path: Path) -> None:
    story = write_story(tmp_path, "title: x\nscenes:\n  - image: img/01.png\n    motion: spin\n")
    result = runner.invoke(app, ["captions", str(story)])
    assert result.exit_code == 2
    assert "story.yaml:4: scene [1].motion" in result.stderr


def test_captions_and_meta(project: Path) -> None:
    result = runner.invoke(app, ["captions", str(project)])
    assert result.exit_code == 0, result.stderr
    srt = (project.parent / "captions.srt").read_text(encoding="utf-8")
    assert srt.startswith("1\n00:00:00,000 --> ")
    assert "Follow for part 2" in srt
    assert (project.parent / "captions.vtt").read_text(encoding="utf-8").startswith("WEBVTT")

    result = runner.invoke(app, ["meta", str(project)])
    assert result.exit_code == 0, result.stderr
    assert (project.parent / "upload" / "youtube.txt").is_file()


def test_meta_fails_on_errors(project: Path) -> None:
    text = project.read_text(encoding="utf-8").replace('title: "The Lighthouse Keeper"', f'title: "{"x" * 120}"')
    project.write_text(text, encoding="utf-8")
    result = runner.invoke(app, ["meta", str(project), "-o", str(project.parent / "m")])
    assert result.exit_code == 1 and "YouTube Shorts: title is 120 characters" in result.stderr


def test_timing_needs_a_voice(project: Path) -> None:
    result = runner.invoke(app, ["timing", str(project)])
    assert result.exit_code == 2 and "no voice-over" in result.stderr
    result = runner.invoke(app, ["timing", str(project), "--audio", "missing.wav"])
    assert result.exit_code == 2 and "file not found" in result.stderr


def test_missing_ffmpeg_exits_3(project: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("STORYREEL_FFMPEG", str(tmp_path / "none"))
    result = runner.invoke(app, ["render", str(project)])
    assert result.exit_code == 3 and "ffmpeg was not found" in result.stderr
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1 and "missing" in result.stdout


@needs_ffmpeg
def test_doctor(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STORYREEL_FFMPEG", raising=False)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0 and "Everything is ready." in result.stdout
    assert "Sinhala letters join: yes" in result.stdout


@needs_ffmpeg
def test_doctor_reports_broken_text_libraries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STORYREEL_FFMPEG", raising=False)
    monkeypatch.setattr(text, "joins_letters", lambda path: False)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1 and "Reinstall storyreel" in result.stdout


@needs_ffmpeg
def test_timing_write_then_preview(tmp_path: Path) -> None:
    story = write_story(tmp_path, STORY.replace("    duration: 1\n", "") + "voiceover: voice.wav\n", images=3)
    tone(tmp_path / "voice.wav", [("say", 1.0), ("pause", 0.5), ("say", 1.0), ("pause", 0.5), ("say", 1.0)])
    result = runner.invoke(app, ["timing", str(story)])
    assert result.exit_code == 0 and "--write" in result.stdout
    result = runner.invoke(app, ["timing", str(story), "--write"])
    assert result.exit_code == 0 and "Saved" in result.stdout
    assert "duration: 1.25" in story.read_text(encoding="utf-8")
    result = runner.invoke(app, ["preview", str(story)])
    assert result.exit_code == 0, result.stderr
    assert (tmp_path / "preview.mp4").stat().st_size > 1000


@needs_ffmpeg
def test_render_command_reports_the_file(tmp_path: Path) -> None:
    story = write_story(tmp_path, STORY, images=3)
    out = tmp_path / "out" / "final.mp4"
    result = runner.invoke(app, ["render", str(story), "-o", str(out)])
    assert result.exit_code == 0, result.stderr
    assert "360x640, 3.0 s" in result.stdout and out.is_file()


def test_python_m_runs(tmp_path: Path) -> None:
    import subprocess
    import sys

    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run([sys.executable, "-m", "storyreel", "--version"], capture_output=True, text=True, env=env)
    assert out.stdout.strip() == f"storyreel {__version__}"
