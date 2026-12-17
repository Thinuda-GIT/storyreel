from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from storyreel import ffmpeg

from .conftest import needs_ffmpeg


def test_parse_version() -> None:
    assert ffmpeg.parse_version("ffmpeg version 6.1.1-3ubuntu5 Copyright") == (6, 1)
    assert ffmpeg.parse_version("ffmpeg version n7.0 Copyright") == (7, 0)
    assert ffmpeg.parse_version("ffmpeg version N-112345-gabc") is None


@pytest.mark.parametrize("platform", ["linux", "darwin", "win32", "freebsd14"])
def test_install_hint_names_a_command(monkeypatch: pytest.MonkeyPatch, platform: str) -> None:
    monkeypatch.setattr(ffmpeg.sys, "platform", platform)
    # The Windows package is called "Gyan.FFmpeg", so compare without case.
    assert "ffmpeg" in ffmpeg.install_hint().lower()


def test_override_that_does_not_exist(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("STORYREEL_FFMPEG", str(tmp_path / "nope"))
    with pytest.raises(ffmpeg.FFmpegMissing, match="ffmpeg was not found"):
        ffmpeg.find_tools()


def test_missing_from_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("STORYREEL_FFMPEG", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ffmpeg.FFmpegMissing):
        ffmpeg.find_tools()


def test_concat_path_quotes() -> None:
    p = ffmpeg.concat_path(Path("/tmp/it's here.png"))
    assert p.startswith("'") and p.endswith("here.png'") and "'\\''" in p


def test_show_command() -> None:
    shown = ffmpeg.show_command(["ffmpeg", "-i", "my file.mp4"])
    assert "my file.mp4" in shown and ("'my file.mp4'" in shown or '"my file.mp4"' in shown)


def fake_tool(tmp_path: Path, name: str, script: str) -> str:
    """A small Python program standing in for ffmpeg."""
    path = tmp_path / f"{name}.py"
    path.write_text(script, encoding="utf-8")
    if os.name == "nt":
        launcher = tmp_path / f"{name}.bat"
        launcher.write_text(f'@"{sys.executable}" "{path}" %*\n', encoding="utf-8")
        return str(launcher)
    launcher = tmp_path / name
    launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{path}" "$@"\n', encoding="utf-8")
    launcher.chmod(0o755)
    return str(launcher)


def test_old_ffmpeg_is_refused(tmp_path: Path) -> None:
    exe = fake_tool(tmp_path, "ffmpeg", "print('ffmpeg version 4.2.7 Copyright')\n")
    tools = ffmpeg.Tools(exe, exe)
    with pytest.raises(ffmpeg.FFmpegMissing, match="too old"):
        ffmpeg.check_version(tools)


def test_run_reports_progress_and_errors(tmp_path: Path) -> None:
    script = (
        "import sys\n"
        "print('out_time_us=500000', flush=True)\n"
        "print('out_time_us=N/A', flush=True)\n"
        "if '--fail' in sys.argv:\n"
        "    sys.stderr.write('Something broke\\n'); sys.exit(1)\n"
    )
    exe = fake_tool(tmp_path, "ffmpeg", script)
    tools = ffmpeg.Tools(exe, exe)
    seen: list[float] = []
    printed: list[str] = []
    ffmpeg.run(tools, ["x"], seconds=1.0, on_progress=seen.append, verbose=True, echo=printed.append)
    assert seen == [0.5, 1.0]
    assert "-progress" in printed[0]
    with pytest.raises(ffmpeg.FFmpegError, match="Something broke"):
        ffmpeg.run(tools, ["--fail"])


def test_probe_error(tmp_path: Path) -> None:
    exe = fake_tool(tmp_path, "ffprobe", "import sys\nsys.stderr.write('bad file')\nsys.exit(1)\n")
    with pytest.raises(ffmpeg.FFmpegError, match="bad file"):
        ffmpeg.probe(ffmpeg.Tools(exe, exe), tmp_path / "x.wav")


def test_duration_missing(tmp_path: Path) -> None:
    exe = fake_tool(tmp_path, "ffprobe", "print('{\"format\": {}}')\n")
    with pytest.raises(ffmpeg.FFmpegError, match="how long"):
        ffmpeg.duration(ffmpeg.Tools(exe, exe), tmp_path / "x.wav")


@needs_ffmpeg
def test_real_tools() -> None:
    tools = ffmpeg.find_tools()
    ffmpeg.check_version(tools)
    assert ffmpeg.version(tools).startswith("ffmpeg version")
    with pytest.raises(ffmpeg.FFmpegError):
        ffmpeg.run_capture(tools, ["-i", "missing-file.wav", "-f", "null", "-"])
    assert subprocess.run([tools.ffprobe, "-version"], capture_output=True, check=False).returncode == 0
