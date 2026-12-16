"""Slow camera moves over still pictures (the "Ken Burns" effect), as ffmpeg filters.

ffmpeg's zoompan filter crops at whole pixels, which makes slow moves wobble. storyreel uses
the perspective filter instead: it samples the picture between pixels, so a move of a third
of a pixel per frame stays smooth. The move is eased so it starts and stops gently.
"""

from __future__ import annotations

from .config import MOTIONS

#: How far a zoom goes (0.12 is 12% closer), and how much a pan is zoomed in to have room to move.
ZOOM = 0.12


def eased(frames: int) -> str:
    """An ffmpeg expression going from 0 to 1 over ``frames`` frames, slow at both ends."""
    if frames <= 1:
        return "0"
    return f"(1-cos(PI*min(in/{frames - 1},1)))/2"


def window(motion: str, frames: int) -> tuple[str, str, str]:
    """Zoom, left and top of the visible part of the picture, as expressions of W, H and the frame."""
    if motion not in MOTIONS:
        raise ValueError(f"unknown motion {motion!r}")
    e = eased(frames)
    if motion == "zoom_in":
        z = f"(1+{ZOOM}*{e})"
    elif motion == "zoom_out":
        z = f"(1+{ZOOM}*(1-{e}))"
    elif motion == "none":
        z = "1"
    else:
        z = f"{1 + ZOOM}"
    x = f"(W-W/{z})/2"
    y = f"(H-H/{z})/2"
    if motion == "pan_left":
        x = f"(W-W/{z})*(1-{e})"
    elif motion == "pan_right":
        x = f"(W-W/{z})*{e}"
    elif motion == "pan_up":
        y = f"(H-H/{z})*(1-{e})"
    elif motion == "pan_down":
        y = f"(H-H/{z})*{e}"
    return z, x, y


def perspective(motion: str, frames: int, interpolation: str = "cubic") -> str:
    """The perspective filter that shows the moving window of the picture at full size."""
    z, x, y = window(motion, frames)
    right, bottom = f"{x}+W/{z}", f"{y}+H/{z}"
    corners = f"x0='{x}':y0='{y}':x1='{right}':y1='{y}':x2='{x}':y2='{bottom}':x3='{right}':y3='{bottom}'"
    return f"perspective={corners}:interpolation={interpolation}:sense=source:eval=frame"


def cover(width: int, height: int) -> str:
    """Scale and crop a picture of any shape to fill ``width`` x ``height``."""
    return f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,crop={width}:{height},setsar=1"


def scene_filter(motion: str, frames: int, width: int, height: int, interpolation: str = "cubic") -> str:
    """The filter chain that turns one looped picture into a moving clip."""
    chain = f"{cover(width, height)},format=yuv420p"
    if motion == "none":
        return chain
    return f"{chain},{perspective(motion, frames, interpolation)}"


def backdrop_filter(width: int, height: int) -> str:
    """A blurred, darkened still for the outro card, so its text stands out."""
    sigma = max(8, width // 40)
    return f"{cover(width, height)},gblur=sigma={sigma},eq=brightness=-0.18:saturation=0.8,format=yuv420p"
