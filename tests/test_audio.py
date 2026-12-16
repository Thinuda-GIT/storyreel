from __future__ import annotations

import pytest

from storyreel import audio


def test_voice_and_music_duck_and_normalise() -> None:
    g = audio.graph(3, 4, None, 12.0, 0.2)
    assert "[3:a]" in g and "[4:a]" in g
    assert "sidechaincompress" in g and "volume=0.2" in g
    assert "loudnorm=I=-14" in g and g.endswith("[aout]")
    assert "apad=whole_dur=12.000,atrim=0:12.000" in g


def test_voice_only() -> None:
    g = audio.graph(2, None, None, 5.0, 0.15)
    assert g.startswith("[2:a]") and "sidechain" not in g and "loudnorm" in g


def test_music_only_fades() -> None:
    g = audio.graph(None, 1, None, 8.0, 0.15)
    assert "afade=t=in" in g and "afade=t=out:st=6.000:d=2.000" in g


def test_silence() -> None:
    assert (
        audio.graph(None, None, 5, 3.0, 0.1)
        == "[5:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=0:3.000[aout]"
    )
    with pytest.raises(ValueError):
        audio.graph(None, None, None, 3.0, 0.1)


def test_short_music_fade() -> None:
    assert audio.music_fade(2.0) == "afade=t=in:st=0:d=0.5,afade=t=out:st=1.500:d=0.500"
