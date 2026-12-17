"""The ``storyreel`` command."""

from __future__ import annotations

import functools
import platform
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, ParamSpec, TypeVar

import typer
from PIL import __version__ as pillow_version
from rich.console import Console
from rich.markup import escape
from rich.progress import BarColumn, Progress, TaskProgressColumn, TextColumn, TimeElapsedColumn
from rich.table import Table

from . import __version__, captions, config, ffmpeg, meta, render, sample, text, timing
from .config import StoryError

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    rich_markup_mode=None,
    help="Turn a story file, pictures and a voice-over into a vertical short video.",
)
out = Console(highlight=False, soft_wrap=True)
err = Console(stderr=True, highlight=False, soft_wrap=True)

P = ParamSpec("P")
R = TypeVar("R")

StoryArg = Annotated[Path, typer.Argument(help="The story file, or the folder it is in.")]
VerboseOpt = Annotated[bool, typer.Option("--verbose", "-v", help="Print every ffmpeg command.")]


def friendly(fn: Callable[P, R]) -> Callable[P, R]:
    """Show known problems as short messages with what to do, instead of a traceback."""

    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return fn(*args, **kwargs)
        except StoryError as e:
            for problem in e.problems:
                err.print(f"[red]Error:[/] {escape(problem)}", markup=True, soft_wrap=True)
            raise typer.Exit(2) from None
        except ffmpeg.FFmpegMissing as e:
            err.print(f"[red]Error:[/] {escape(str(e))}", markup=True, soft_wrap=True)
            raise typer.Exit(3) from None
        except (ffmpeg.FFmpegError, FileExistsError, ValueError, OSError) as e:
            err.print(f"[red]Error:[/] {escape(str(e))}", markup=True, soft_wrap=True)
            raise typer.Exit(1) from None

    return wrapper


def _version(value: bool) -> None:
    if value:
        out.print(f"storyreel {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show the version and exit.")
    ] = False,
) -> None:
    """Turn a story file, pictures and a voice-over into a vertical short video."""


@app.command()
@friendly
def init(
    folder: Annotated[Path, typer.Argument(help="Folder to create.")] = Path("my-video"),
    lang: Annotated[str, typer.Option(help="Language of the example text: en or si (Sinhala).")] = "en",
    force: Annotated[bool, typer.Option(help="Replace files that are already there.")] = False,
) -> None:
    """Make an example project with three pictures and a story file."""
    sample.create(folder, lang, force)
    out.print(f"Made an example project in {folder}")
    out.print(f"Next:  cd {folder}  and run  storyreel preview")


def _render(story: Path, output: Path | None, preview: bool, verbose: bool, keep_temp: bool) -> None:
    project = config.load(story)
    target = output or project.root / ("preview.mp4" if preview else "video.mp4")
    columns = (
        TextColumn("{task.description:<28}"),
        BarColumn(),
        TaskProgressColumn(),
        TimeElapsedColumn(),
    )
    with Progress(*columns, console=err, transient=True, disable=verbose or not err.is_terminal) as bar:
        task = bar.add_task("Starting", total=1.0)

        def progress(fraction: float, label: str) -> None:
            bar.update(task, completed=fraction, description=label)

        result = render.render(
            project,
            target,
            preview=preview,
            verbose=verbose,
            keep_temp=keep_temp,
            progress=progress,
            echo=lambda s: bar.console.print(s, soft_wrap=True, markup=False),
        )
    size_mb = result.path.stat().st_size / 1_000_000
    out.print(f"Done: {result.path}  ({result.width}x{result.height}, {result.seconds:.1f} s, {size_mb:.1f} MB)")


@app.command("render")
@friendly
def render_cmd(
    story: StoryArg = Path("story.yaml"),
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Video file to write.")] = None,
    verbose: VerboseOpt = False,
    keep_temp: Annotated[bool, typer.Option(help="Keep the working files, for debugging.")] = False,
) -> None:
    """Render the finished video (H.264 MP4, ready to upload)."""
    _render(story, output, False, verbose, keep_temp)


@app.command()
@friendly
def preview(
    story: StoryArg = Path("story.yaml"),
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Video file to write.")] = None,
    verbose: VerboseOpt = False,
) -> None:
    """Render a quick, half-size draft to check timing and captions."""
    _render(story, output, True, verbose, False)


@app.command("timing")
@friendly
def timing_cmd(
    story: StoryArg = Path("story.yaml"),
    audio: Annotated[Path | None, typer.Option(help="Voice-over to use instead of the one in the story.")] = None,
    write: Annotated[bool, typer.Option(help="Save the scene lengths in the story file.")] = False,
    noise: Annotated[float, typer.Option(help="How quiet a pause is, in dB. Try -35 for a noisy recording.")] = -30.0,
    min_silence: Annotated[float, typer.Option(help="Shortest pause between sentences, in seconds.")] = 0.3,
) -> None:
    """Fit each scene to its sentence in the voice-over, using the pauses between sentences."""
    project = config.load(story)
    voice = audio.resolve() if audio else project.voiceover
    if voice is None:
        raise StoryError([f"{project.path.name}: no voice-over. Add 'voiceover: audio/voice.wav' or use --audio."])
    if not voice.is_file():
        raise StoryError([f"{voice}: file not found."])
    tools = ffmpeg.find_tools()
    texts = [s.text for s in project.story.scenes]
    found = timing.from_voiceover(tools, voice, texts, noise, min_silence)
    table = Table("Scene", "Starts", "Lasts", "Text")
    start = 0.0
    for i, (d, said) in enumerate(zip(found, texts, strict=True), start=1):
        short = said if len(said) <= 40 else said[:39] + "\u2026"
        table.add_row(str(i), f"{start:6.2f} s", f"{d:5.2f} s", short)
        start += d
    out.print(table)
    if write:
        config.write_durations(project.path, found)
        out.print(f"Saved the scene lengths in {project.path}")
    else:
        out.print("Run again with --write to save these lengths in the story file.")


@app.command("captions")
@friendly
def captions_cmd(
    story: StoryArg = Path("story.yaml"),
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help="Subtitle file; a .vtt is written next to it.")
    ] = None,
) -> None:
    """Write SRT and WebVTT subtitle files with the same timing as the video."""
    project = config.load(story)
    durations, _ = render.scene_durations(project, None, lambda s: err.print(s, markup=False))
    fps = project.story.fps
    plan = render.shots(project, durations, fps)
    w, h = project.story.size
    renderer = captions.Renderer(project.story.captions, project.font, w, h)
    pages = render.caption_pages(plan, fps, renderer, project.story.captions.max_lines)
    srt = output or project.root / "captions.srt"
    vtt = srt.with_suffix(".vtt")
    srt.write_text(captions.to_srt(pages), encoding="utf-8", newline="\n")
    vtt.write_text(captions.to_vtt(pages), encoding="utf-8", newline="\n")
    out.print(f"Wrote {srt} and {vtt} ({len(pages)} captions)")


@app.command("meta")
@friendly
def meta_cmd(
    story: StoryArg = Path("story.yaml"),
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Folder for the text files.")] = None,
    limits: Annotated[
        Path | None, typer.Option(help="Your own limits file, in the same format as limits.json.")
    ] = None,
) -> None:
    """Write upload text for YouTube Shorts, TikTok, Instagram and Facebook, and check their limits."""
    project = config.load(story)
    rules = meta.load_limits(limits)
    folder = output or project.root / "upload"
    paths = meta.write(project.story, rules, folder)
    findings = meta.check(project.story, rules)
    names = {p.key: p.name for p in rules.platforms} | {"all": "All platforms"}
    for f in findings:
        colour = "red" if f.level == "error" else "yellow"
        err.print(
            f"[{colour}]{f.level.title()}:[/] {escape(names[f.platform])}: {escape(f.message)}",
            markup=True,
            soft_wrap=True,
        )
    out.print(f"Wrote {len(paths)} files in {folder} (limits last checked {rules.last_checked}).")
    if any(f.level == "error" for f in findings):
        raise typer.Exit(1)


@app.command()
def doctor() -> None:
    """Check that ffmpeg, the text libraries and the font are ready."""
    ok = True
    out.print(f"storyreel  {__version__} on Python {platform.python_version()} ({sys.platform})")
    try:
        tools = ffmpeg.find_tools()
        out.print(f"ffmpeg     {ffmpeg.version(tools)}")
        out.print(f"           {tools.ffmpeg}")
        ffmpeg.check_version(tools)
    except ffmpeg.FFmpegMissing as e:
        ok = False
        out.print(f"ffmpeg     missing. {e}")
    out.print(f"Pillow     {pillow_version}")
    joins = text.joins_letters(str(config.bundled_font()))
    out.print(f"Text       {text.versions()}, Sinhala letters join: {'yes' if joins else 'NO'}")
    if not joins:
        ok = False
        out.print("           Reinstall storyreel to repair its text libraries.")
    out.print(f"Font       {config.bundled_font()}")
    out.print("Everything is ready." if ok else "Fix the problems above, then run storyreel doctor again.")
    if not ok:
        raise typer.Exit(1)
