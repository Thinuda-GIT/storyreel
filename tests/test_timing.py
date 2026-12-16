from __future__ import annotations

import pytest

from storyreel import timing
from storyreel.timing import Silence

LOG = """
[silencedetect @ 0x1] silence_start: -0.002
[silencedetect @ 0x1] silence_end: 0.4 | silence_duration: 0.402
[silencedetect @ 0x1] silence_start: 3.2
[silencedetect @ 0x1] silence_end: 3.8 | silence_duration: 0.6
[silencedetect @ 0x1] silence_start: 5.0
[silencedetect @ 0x1] silence_end: 5.3 | silence_duration: 0.3
[silencedetect @ 0x1] silence_start: 7.0
[silencedetect @ 0x1] silence_end: 7.8 | silence_duration: 0.8
[silencedetect @ 0x1] silence_start: 10.5
"""


def test_parse_silences() -> None:
    found = timing.parse_silences(LOG, 11.0)
    assert found[0] == Silence(0.0, 0.4)
    assert found[-1] == Silence(10.5, 11.0)
    assert len(found) == 5
    assert found[1].middle == pytest.approx(3.5)


def test_weights() -> None:
    assert timing.weights(["aa", "aaaaaa", ""]) == pytest.approx([2 / 9, 6 / 9, 1 / 9])


def test_split_prefers_long_pauses_near_the_expected_place() -> None:
    silences = timing.parse_silences(LOG, 11.0)
    # Three scenes of similar length: the cuts go at the long pauses (3.5 and 7.4),
    # not the short one at 5.15.
    cuts = timing.split(silences, 11.0, [1 / 3, 1 / 3, 1 / 3])
    assert cuts == [3.5, 7.4]
    assert timing.durations(cuts, 11.0) == [3.5, 3.9, 3.6]


def test_split_uses_every_pause_when_there_are_just_enough() -> None:
    silences = timing.parse_silences(LOG, 11.0)
    cuts = timing.split(silences, 11.0, [0.25, 0.25, 0.25, 0.25])
    assert cuts == [3.5, 5.15, 7.4]


def test_split_falls_back_to_text_length_without_pauses() -> None:
    cuts = timing.split([], 10.0, [0.5, 0.5])
    assert cuts == [5.0]
    assert timing.split([], 10.0, [1.0]) == []


def test_split_never_makes_tiny_scenes() -> None:
    silences = [Silence(0.2, 0.3), Silence(9.7, 9.8)]
    cuts = timing.split(silences, 10.0, [0.5, 0.5])
    assert cuts == [5.0]


def test_durations_add_up() -> None:
    assert timing.durations([1.0, 2.5], 4.0) == [1.0, 1.5, 1.5]
