"""The sound of the video: voice-over, background music that ducks under the voice, and loudness."""

from __future__ import annotations

#: Loudness target used by YouTube, TikTok, Instagram and Facebook (integrated LUFS).
TARGET_LUFS = -14
TRUE_PEAK = -1.5
SAMPLE_RATE = 48000

_FORMAT = f"aformat=sample_rates={SAMPLE_RATE}:channel_layouts=stereo"
_LOUDNORM = f"loudnorm=I={TARGET_LUFS}:TP={TRUE_PEAK}:LRA=11,aresample={SAMPLE_RATE}"


def music_fade(seconds: float) -> str:
    """Fade the music in and out so it does not start or stop abruptly."""
    fade_out = min(2.0, seconds / 4)
    return f"afade=t=in:st=0:d=0.5,afade=t=out:st={max(0.0, seconds - fade_out):.3f}:d={fade_out:.3f}"


def graph(voice: int | None, music: int | None, silence: int | None, seconds: float, music_volume: float) -> str:
    """An ffmpeg filter graph ending in ``[aout]``. Arguments are input numbers, or None if absent.

    With both voice and music, the music is quieter while the voice speaks (side-chain
    compression), and the mix is normalised to -14 LUFS.
    """
    trim = f"apad=whole_dur={seconds:.3f},atrim=0:{seconds:.3f}"
    if voice is not None and music is not None:
        return (
            f"[{voice}:a]{_FORMAT},{trim},asplit=2[voice][key];"
            f"[{music}:a]{_FORMAT},atrim=0:{seconds:.3f},volume={music_volume:g},{music_fade(seconds)}[bed];"
            "[bed][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked];"
            f"[voice][ducked]amix=inputs=2:duration=first:normalize=0,{_LOUDNORM}[aout]"
        )
    if voice is not None:
        return f"[{voice}:a]{_FORMAT},{trim},{_LOUDNORM}[aout]"
    if music is not None:
        return f"[{music}:a]{_FORMAT},atrim=0:{seconds:.3f},{music_fade(seconds)},{_LOUDNORM}[aout]"
    if silence is None:
        raise ValueError("a silent input is needed when there is no voice-over or music")
    return f"[{silence}:a]{_FORMAT},atrim=0:{seconds:.3f}[aout]"
