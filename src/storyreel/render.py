"""Turning a story into a finished video.

Each scene is first made into a short clip with its camera move. The final pass joins the
clips with crossfades, lays the captions on top, mixes the sound and encodes an MP4 that the
platforms accept as it is.
"""

from __future__ import annotations

import math
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

from . import audio, captions, motion, timing
from .config import Project, check_transition, estimate_duration
from .ffmpeg import Tools, check_version, duration, find_tools, run

Progress = Callable[[float, str], None]
Echo = Callable[[str], None]


@dataclass(frozen=True)
class Quality:
    """Encoding settings for a final render or a quick preview."""

    scale: float
    interpolation: str
    clip_crf: int
    crf: int
    preset: str
    audio_bitrate: str


FINAL = Quality(scale=1.0, interpolation="cubic", clip_crf=12, crf=20, preset="medium", audio_bitrate="192k")
PREVIEW = Quality(scale=0.5, interpolation="linear", clip_crf=24, crf=28, preset="ultrafast", audio_bitrate="128k")


@dataclass(frozen=True)
class Shot:
    """One clip in the video: a scene or the outro."""

    image: Path
    motion: str
    frames: int
    text: str
    outro: bool = False


@dataclass(frozen=True)
class Result:
    """What was made."""

    path: Path
    seconds: float
    width: int
    height: int
    timing: str


def output_size(project: Project, quality: Quality) -> tuple[int, int]:
    """Video size, rounded to even numbers as H.264 needs."""
    w, h = project.story.size
    return max(2, round(w * quality.scale / 2) * 2), max(2, round(h * quality.scale / 2) * 2)


def scene_durations(project: Project, tools: Tools | None, echo: Echo) -> tuple[list[float], str]:
    """Scene lengths and where they came from: "file", "voice-over" or "estimate"."""
    given = project.durations()
    if given is not None:
        return given, "file"
    scenes = project.story.scenes
    if project.voiceover is not None:
        tools = tools or find_tools()
        found = timing.from_voiceover(tools, project.voiceover, [s.text for s in scenes])
        echo(
            f"Scene lengths follow the pauses in {project.voiceover.name}. "
            "Run 'storyreel timing --write' to save them in the story file and adjust them."
        )
        return found, "voice-over"
    return [s.duration if s.duration is not None else estimate_duration(s.text) for s in scenes], "estimate"


def shots(project: Project, durations: list[float], fps: int) -> list[Shot]:
    """Scenes plus the outro, with whole-frame lengths."""
    out = [
        Shot(img, s.motion, max(1, round(d * fps)), s.text)
        for img, s, d in zip(project.images, project.story.scenes, durations, strict=True)
    ]
    outro = project.story.outro
    if outro is not None:
        image = project.outro_image or project.images[-1]
        out.append(Shot(image, "backdrop", max(1, round(outro.duration * fps)), outro.text, outro=True))
    return out


def upright(image: Path, folder: Path, index: int) -> Path:
    """Phone photos are often stored sideways with a rotation tag; return an upright copy if so."""
    try:
        with Image.open(image) as im:
            if im.getexif().get(0x0112, 1) in (None, 1):
                return image
            fixed = ImageOps.exif_transpose(im)
            path = folder / f"upright_{index:03d}.png"
            fixed.save(path, compress_level=1)
            return path
    except (OSError, ValueError):
        return image


def caption_pages(plan: list[Shot], fps: int, renderer: captions.Renderer, max_lines: int) -> list[captions.Page]:
    """Caption pages for every shot, timed to the frames each shot is on screen."""
    pages: list[captions.Page] = []
    t = 0
    for shot in plan:
        start, end = t / fps, (t + shot.frames) / fps
        t += shot.frames
        if shot.outro:
            # The outro is one centred card in a bigger font.
            lines = captions.wrap(shot.text.split(), renderer.measure_outro, renderer.max_width)
            if lines:
                pages.append(captions.Page(tuple(tuple(x) for x in lines), round(start, 3), round(end, 3), outro=True))
        else:
            segment = captions.Segment(shot.text, start, end)
            pages += captions.timeline([segment], renderer.measure, renderer.max_width, max_lines)
    return pages


def xfade_graph(count: int, frames: list[int], fade: int, fps: int) -> str:
    """Join ``count`` clips (inputs 0..count-1) with crossfades, ending in ``[base]``.

    Clip k lasts frames[k] plus the fade (except the last), and fades into the next clip
    exactly when the next scene's narration starts.
    """
    prep = "".join(f"[{i}:v]settb=AVTB,setpts=PTS-STARTPTS,fps={fps}[c{i}];" for i in range(count))
    if count == 1:
        return prep + "[c0]null[base]"
    if fade == 0:
        joined = "".join(f"[c{i}]" for i in range(count))
        return prep + f"{joined}concat=n={count}:v=1:a=0[base]"
    parts = []
    previous = "c0"
    elapsed = 0
    for k in range(1, count):
        elapsed += frames[k - 1]
        label = "base" if k == count - 1 else f"x{k}"
        parts.append(
            f"[{previous}][c{k}]xfade=transition=fade:duration={fade / fps:.6f}:offset={elapsed / fps:.6f}[{label}]"
        )
        previous = label
    return prep + ";".join(parts)


def render(
    project: Project,
    output: Path,
    *,
    preview: bool = False,
    verbose: bool = False,
    keep_temp: bool = False,
    progress: Progress | None = None,
    echo: Echo = print,
) -> Result:
    """Render the story to ``output``."""
    tools = find_tools()
    check_version(tools)
    quality = PREVIEW if preview else FINAL
    story = project.story
    fps = story.fps
    width, height = output_size(project, quality)

    durations, source = scene_durations(project, tools, echo)
    check_transition(durations, story.transition)
    plan = shots(project, durations, fps)
    fade = round(story.transition * fps) if len(plan) > 1 else 0
    frames = [s.frames for s in plan]
    total_frames = sum(frames)
    seconds = total_frames / fps

    if project.voiceover is not None and source == "file":
        voice = duration(tools, project.voiceover)
        scenes_end = sum(frames[: len(story.scenes)]) / fps
        if voice > scenes_end + 0.25:
            echo(
                f"Warning: the voice-over lasts {voice:.1f} s but the scenes add up to {scenes_end:.1f} s, "
                "so the end of the voice will be cut. Run 'storyreel timing --write' to fit the scenes to it."
            )
    if not captions.has_raqm():
        echo("Warning: " + captions.RAQM_WARNING)

    work = Path(tempfile.mkdtemp(prefix="storyreel-"))
    clip_weight = (total_frames + fade * (len(plan) - 1)) * 0.4
    final_weight = total_frames * 1.0
    done = 0.0

    def reporter(weight: float, label: str) -> Callable[[float], None]:
        def report(fraction: float) -> None:
            if progress:
                progress((done + fraction * weight) / (clip_weight + final_weight), label)

        return report

    try:
        # 1. One clip per scene, with its camera move.
        clips: list[Path] = []
        for i, shot in enumerate(plan):
            length = shot.frames + (fade if i < len(plan) - 1 else 0)
            image = upright(shot.image, work, i)
            if shot.outro:
                chain = motion.backdrop_filter(width, height)
            else:
                chain = motion.scene_filter(shot.motion, length, width, height, quality.interpolation)
            clip = work / f"clip_{i:03d}.mp4"
            weight = length * 0.4
            label = "Outro" if shot.outro else f"Scene {i + 1} of {len(story.scenes)}"
            run(
                tools,
                [
                    *("-framerate", str(fps), "-loop", "1", "-i", str(image)),
                    *("-filter_complex", f"[0:v]{chain}[v]", "-map", "[v]", "-frames:v", str(length)),
                    *("-c:v", "libx264", "-preset", "ultrafast", "-crf", str(quality.clip_crf), "-an", str(clip)),
                ],
                seconds=length / fps,
                on_progress=reporter(weight, label),
                verbose=verbose,
                echo=echo,
            )
            done += weight
            clips.append(clip)

        # 2. Caption pictures, timed to each scene.
        args: list[str] = []
        for clip in clips:
            args += ["-i", str(clip)]
        next_input = len(clips)
        graph = xfade_graph(len(clips), frames, fade, fps)
        caption_input: int | None = None
        if story.captions.mode != "none":
            renderer = captions.Renderer(story.captions, project.font, width, height)
            pages = caption_pages(plan, fps, renderer, story.captions.max_lines)
            if pages:
                pictures = captions.render_frames(pages, renderer, story.captions.mode, work / "captions")
                blank = captions.blank_frame(work / "blank.png", width, height)
                listing = work / "captions.txt"
                listing.write_text(captions.concat_list(pictures, blank, seconds), encoding="utf-8")
                args += ["-f", "concat", "-safe", "0", "-i", str(listing)]
                caption_input = next_input
                next_input += 1
        if caption_input is not None:
            graph += f";[{caption_input}:v]format=rgba[cap];[base][cap]overlay=0:0:format=auto[ov];[ov]"
        else:
            graph += ";[base]"
        graph += f"fps={fps},format=yuv420p[vout]"

        # 3. Sound.
        voice_input = music_input = silence_input = None
        if project.voiceover is not None:
            args += ["-i", str(project.voiceover)]
            voice_input = next_input
            next_input += 1
        if project.music is not None:
            args += ["-stream_loop", "-1", "-i", str(project.music)]
            music_input = next_input
            next_input += 1
        if voice_input is None and music_input is None:
            args += ["-f", "lavfi", "-i", f"anullsrc=r={audio.SAMPLE_RATE}:cl=stereo"]
            silence_input = next_input
            next_input += 1
        graph += ";" + audio.graph(voice_input, music_input, silence_input, seconds, story.music_volume)

        # 4. The final encode.
        output.parent.mkdir(parents=True, exist_ok=True)
        run(
            tools,
            [
                *args,
                *("-filter_complex", graph, "-map", "[vout]", "-map", "[aout]"),
                *("-c:v", "libx264", "-profile:v", "high", "-preset", quality.preset, "-crf", str(quality.crf)),
                *("-pix_fmt", "yuv420p", "-r", str(fps)),
                *("-c:a", "aac", "-b:a", quality.audio_bitrate, "-ar", str(audio.SAMPLE_RATE)),
                *("-movflags", "+faststart", "-t", f"{seconds:.3f}", str(output)),
            ],
            seconds=seconds,
            on_progress=reporter(final_weight, "Joining and encoding"),
            verbose=verbose,
            echo=echo,
        )
    finally:
        if keep_temp:
            echo(f"Working files kept in {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    return Result(output, math.floor(seconds * 1000) / 1000, width, height, source)
