"""Finding and running ffmpeg and ffprobe."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

INSTALL_HINTS = {
    "win32": "Install it with:  winget install --id Gyan.FFmpeg   (then open a new terminal)",
    "darwin": "Install it with Homebrew:  brew install ffmpeg",
    "linux": "Install it with your package manager, for example:  sudo apt install ffmpeg",
}

#: Oldest ffmpeg known to have every filter storyreel uses (xfade arrived in 4.3).
MIN_VERSION = (4, 3)


class FFmpegMissing(Exception):
    """ffmpeg or ffprobe is not installed, or is too old."""


class FFmpegError(Exception):
    """ffmpeg ran but failed."""


@dataclass(frozen=True)
class Tools:
    """Paths to the ffmpeg and ffprobe programs."""

    ffmpeg: str
    ffprobe: str


def install_hint() -> str:
    """How to install ffmpeg on this computer."""
    key = "linux" if sys.platform.startswith("linux") else sys.platform
    return INSTALL_HINTS.get(key, "Download it from https://ffmpeg.org/download.html")


def find_tools() -> Tools:
    """Locate ffmpeg and ffprobe. STORYREEL_FFMPEG and STORYREEL_FFPROBE override the PATH."""
    found: dict[str, str] = {}
    for name in ("ffmpeg", "ffprobe"):
        override = os.environ.get(f"STORYREEL_{name.upper()}")
        path = override or shutil.which(name)
        if not path or (override and not Path(override).is_file()):
            raise FFmpegMissing(f"{name} was not found. storyreel needs ffmpeg 4.3 or newer.\n{install_hint()}")
        found[name] = path
    return Tools(found["ffmpeg"], found["ffprobe"])


def parse_version(text: str) -> tuple[int, int] | None:
    """Major and minor version from ``ffmpeg -version`` output. Builds from git return None."""
    m = re.search(r"version\s+n?(\d+)\.(\d+)", text)
    return (int(m[1]), int(m[2])) if m else None


def version(tools: Tools) -> str:
    """The first line of ``ffmpeg -version``."""
    out = subprocess.run([tools.ffmpeg, "-version"], capture_output=True, text=True, check=False)
    return out.stdout.splitlines()[0] if out.stdout else "unknown"


def check_version(tools: Tools) -> None:
    """Fail early with a clear message when ffmpeg is too old."""
    v = parse_version(version(tools))
    if v is not None and v < MIN_VERSION:
        raise FFmpegMissing(f"ffmpeg {v[0]}.{v[1]} is too old; storyreel needs 4.3 or newer.\n{install_hint()}")


def show_command(cmd: Sequence[str]) -> str:
    """A command as you would type it in this computer's terminal."""
    return subprocess.list2cmdline(list(cmd)) if os.name == "nt" else shlex.join(cmd)


def probe(tools: Tools, path: Path) -> dict[str, Any]:
    """ffprobe's description of a media file's format and streams."""
    out = subprocess.run(
        [tools.ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if out.returncode != 0:
        raise FFmpegError(f"Could not read {path}: {out.stderr.strip() or 'unknown error'}")
    result: dict[str, Any] = json.loads(out.stdout)
    return result


def duration(tools: Tools, path: Path) -> float:
    """Length of an audio or video file in seconds."""
    info = probe(tools, path)
    value = info.get("format", {}).get("duration")
    if value is None:
        raise FFmpegError(f"Could not tell how long {path} is. Is it an audio or video file?")
    return float(value)


def run(
    tools: Tools,
    args: Sequence[str],
    *,
    seconds: float | None = None,
    on_progress: Callable[[float], None] | None = None,
    verbose: bool = False,
    echo: Callable[[str], None] = print,
) -> None:
    """Run ffmpeg with ``args``, reporting progress from 0 to 1 when ``seconds`` is known."""
    cmd = [tools.ffmpeg, "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-nostats"]
    cmd += ["-progress", "pipe:1", *args]
    if verbose:
        echo(show_command(cmd))
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as err:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, text=True)
        assert proc.stdout is not None
        for line in proc.stdout:
            if on_progress and seconds and line.startswith("out_time_us="):
                value = line.split("=", 1)[1].strip()
                if value.lstrip("-").isdigit():
                    on_progress(min(1.0, max(0.0, int(value) / 1e6 / seconds)))
        code = proc.wait()
        err.seek(0)
        message = err.read().strip()
    if code != 0:
        tail = "\n".join(message.splitlines()[-12:]) or f"exit code {code}"
        raise FFmpegError(f"ffmpeg failed:\n{tail}\nRun again with --verbose to see the full command.")
    if on_progress:
        on_progress(1.0)


def run_capture(tools: Tools, args: Sequence[str]) -> str:
    """Run ffmpeg and return what it printed to stderr (used for analysis filters)."""
    cmd = [tools.ffmpeg, "-hide_banner", "-nostdin", "-nostats", *args]
    out = subprocess.run(cmd, capture_output=True, text=True, errors="replace", check=False)
    if out.returncode != 0:
        tail = "\n".join(out.stderr.strip().splitlines()[-8:])
        raise FFmpegError(f"ffmpeg failed:\n{tail}")
    return out.stderr


def concat_path(path: Path) -> str:
    """A path quoted for an ffmpeg concat list. Forward slashes work on Windows too."""
    return "'" + path.resolve().as_posix().replace("'", "'\\''") + "'"
