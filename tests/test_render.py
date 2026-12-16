from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from PIL import Image

from storyreel import captions, config, ffmpeg, render
from storyreel.config import Captions

from .conftest import needs_ffmpeg, write_story


def tone(path: Path, parts: list[tuple[str, float]]) -> Path:
    """A test "voice": tones for speech and silence for pauses."""
    inputs: list[str] = []
    for kind, seconds in parts:
        source = f"sine=f=330:d={seconds}" if kind == "say" else f"anullsrc=r=44100:cl=mono:d={seconds}"
        inputs += ["-f", "lavfi", "-i", source]
    n = len(parts)
    joined = "".join(f"[{i}]" for i in range(n))
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", f"{joined}concat=n={n}:v=0:a=1", str(path)],
        check=True,
    )
    return path


def streams(path: Path) -> dict[str, dict[str, object]]:
    info = ffmpeg.probe(ffmpeg.find_tools(), path)
    out = {s["codec_type"]: s for s in info["streams"]}
    out["format"] = info["format"]
    return out


STORY = """title: Smoke test
resolution: 360x640
fps: 25
transition: 0.3
music_volume: 0.2
scenes:
  - image: img/01.png
    text: "First words here"
    duration: 1
    motion: zoom_in
  - image: img/02.png
    text: "\u0dc1\u0dca\u200d\u0dbb\u0dd3 \u0dbd\u0d82\u0d9a\u0dcf"
    duration: 1
    motion: pan_left
  - image: img/03.png
    text: "Last one"
    duration: 1
    motion: zoom_out
"""


@needs_ffmpeg
def test_smoke_render_three_seconds(tmp_path: Path) -> None:
    story = write_story(tmp_path, STORY + "voiceover: voice.wav\nmusic: music.wav\n", images=3)
    tone(tmp_path / "voice.wav", [("say", 0.8), ("pause", 0.4), ("say", 1.2)])
    tone(tmp_path / "music.wav", [("say", 1.0)])
    progress: list[float] = []
    result = render.render(
        config.load(story), tmp_path / "out.mp4", progress=lambda f, _: progress.append(f), echo=lambda s: None
    )
    s = streams(result.path)
    assert abs(float(s["format"]["duration"]) - 3.0) <= 0.1  # type: ignore[arg-type]
    video, sound = s["video"], s["audio"]
    assert (video["width"], video["height"]) == (360, 640)
    assert video["codec_name"] == "h264" and video["profile"] == "High" and video["pix_fmt"] == "yuv420p"
    assert sound["codec_name"] == "aac" and sound["sample_rate"] == "48000"
    assert result.timing == "file"
    assert progress and progress[-1] == pytest.approx(1.0) and progress == sorted(progress)


@needs_ffmpeg
def test_preview_without_sound_captions_or_fades(tmp_path: Path) -> None:
    text = STORY.replace("transition: 0.3", "transition: 0").replace("motion: pan_left", "motion: none")
    text += "captions:\n  mode: none\n"
    story = write_story(tmp_path, text, images=3)
    result = render.render(config.load(story), tmp_path / "p.mp4", preview=True, echo=lambda s: None)
    s = streams(result.path)
    assert (s["video"]["width"], s["video"]["height"]) == (180, 320)
    assert "audio" in s  # silent, but present: some platforms reject videos with no sound track
    assert abs(float(s["format"]["duration"]) - 3.0) <= 0.1  # type: ignore[arg-type]


@needs_ffmpeg
def test_scene_lengths_from_the_voice_over_and_an_outro(tmp_path: Path) -> None:
    text = (
        STORY.replace("    duration: 1\n", "")
        + "voiceover: voice.wav\noutro:\n  text: Follow for more\n  duration: 1\n"
    )
    story = write_story(tmp_path, text, images=3)
    tone(tmp_path / "voice.wav", [("say", 1.0), ("pause", 0.5), ("say", 1.0), ("pause", 0.5), ("say", 1.0)])
    messages: list[str] = []
    result = render.render(config.load(story), tmp_path / "v.mp4", preview=True, echo=messages.append)
    assert result.timing == "voice-over"
    assert any("timing --write" in m for m in messages)
    assert abs(result.seconds - 5.0) <= 0.1


@needs_ffmpeg
def test_warns_when_the_voice_is_longer_than_the_scenes(tmp_path: Path) -> None:
    story = write_story(tmp_path, STORY + "voiceover: voice.wav\n", images=3)
    tone(tmp_path / "voice.wav", [("say", 5.0)])
    messages: list[str] = []
    render.render(config.load(story), tmp_path / "w.mp4", preview=True, echo=messages.append)
    assert any("end of the voice will be cut" in m for m in messages)


@needs_ffmpeg
def test_keep_temp_and_verbose(tmp_path: Path) -> None:
    story = write_story(tmp_path, STORY.replace("transition: 0.3", "transition: 0.2"), images=3)
    messages: list[str] = []
    render.render(
        config.load(story), tmp_path / "k.mp4", preview=True, verbose=True, keep_temp=True, echo=messages.append
    )
    assert any("perspective=" in m for m in messages)
    kept = Path(next(m for m in messages if m.startswith("Working files kept in")).rsplit(" ", 1)[1])
    assert (kept / "captions.txt").is_file()


def test_estimated_lengths_without_voice(tmp_path: Path) -> None:
    story = write_story(tmp_path, STORY.replace("    duration: 1\n", ""), images=3)
    durations, source = render.scene_durations(config.load(story), None, print)
    assert source == "estimate" and all(d >= config.MIN_SCENE_SECONDS for d in durations)


def test_xfade_graph() -> None:
    g = render.xfade_graph(3, [25, 30, 25], 5, 25)
    assert "xfade=transition=fade:duration=0.200000:offset=1.000000[x1]" in g
    assert "[x1][c2]xfade=transition=fade:duration=0.200000:offset=2.200000[base]" in g
    assert render.xfade_graph(1, [10], 0, 25).endswith("[c0]null[base]")
    assert "concat=n=2:v=1:a=0[base]" in render.xfade_graph(2, [10, 10], 0, 25)


def test_output_size_is_even() -> None:
    p = config.Story(title="t", resolution="1080x1920", scenes=[config.Scene(image="a")])
    project = config.Project(p, Path("s.yaml"), Path("."), [Path("a")], config.bundled_font(), None, None, None)
    assert render.output_size(project, render.FINAL) == (1080, 1920)
    assert render.output_size(project, render.PREVIEW) == (540, 960)


def test_upright_fixes_rotated_photos(tmp_path: Path) -> None:
    im = Image.new("RGB", (40, 20), "red")
    exif = Image.Exif()
    exif[0x0112] = 6  # rotated 90 degrees
    rotated = tmp_path / "r.jpg"
    im.save(rotated, exif=exif)
    fixed = render.upright(rotated, tmp_path, 0)
    assert fixed != rotated and Image.open(fixed).size == (20, 40)
    plain = tmp_path / "p.png"
    im.save(plain)
    assert render.upright(plain, tmp_path, 1) == plain
    broken = tmp_path / "b.jpg"
    broken.write_bytes(b"not a picture")
    assert render.upright(broken, tmp_path, 2) == broken


def test_caption_pages_include_a_centred_outro(tmp_path: Path) -> None:
    shots = [
        render.Shot(Path("a"), "zoom_in", 50, "Hello there friend"),
        render.Shot(Path("a"), "backdrop", 25, "Follow for part 2", outro=True),
    ]
    r = captions.Renderer(Captions(), config.bundled_font(), 360, 640)
    pages = render.caption_pages(shots, 25, r, 2)
    assert pages[-1].outro and pages[-1].start == 2.0 and pages[-1].end == 3.0
    assert pages[0].words[0].text == "Hello"
