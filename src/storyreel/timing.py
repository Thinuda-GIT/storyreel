"""Matching scene lengths to a voice-over, using the pauses between sentences."""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .ffmpeg import Tools, duration, run_capture

#: How quiet counts as a pause, and how long it must last.
NOISE_DB = -30.0
MIN_SILENCE = 0.3
#: A cut placed where there is no pause costs as much as being this many seconds off.
NO_PAUSE_PENALTY = 5.0
#: Longer pauses are more likely to end a sentence: a one-second pause is worth this many seconds.
LONG_PAUSE_BONUS = 1.0
#: No scene is made shorter than this.
MIN_SCENE = 0.8


@dataclass(frozen=True)
class Silence:
    """A pause in the audio, in seconds from the start."""

    start: float
    end: float

    @property
    def middle(self) -> float:
        """The point halfway through the pause."""
        return (self.start + self.end) / 2


_START = re.compile(r"silence_start:\s*(-?[\d.]+)")
_END = re.compile(r"silence_end:\s*(-?[\d.]+)")


def parse_silences(log: str, total: float) -> list[Silence]:
    """Read the pauses from ffmpeg's silencedetect output."""
    out: list[Silence] = []
    start: float | None = None
    for line in log.splitlines():
        if m := _START.search(line):
            start = max(0.0, float(m[1]))
        elif (m := _END.search(line)) and start is not None:
            out.append(Silence(start, float(m[1])))
            start = None
    if start is not None:
        out.append(Silence(start, total))
    return out


def detect_silences(
    tools: Tools, audio: Path, total: float, noise_db: float = NOISE_DB, min_silence: float = MIN_SILENCE
) -> list[Silence]:
    """Find the pauses in an audio file with ffmpeg."""
    detect = f"silencedetect=noise={noise_db}dB:d={min_silence}"
    log = run_capture(tools, ["-i", str(audio), "-af", detect, "-f", "null", "-"])
    return parse_silences(log, total)


def weights(texts: Sequence[str]) -> list[float]:
    """How much of the narration each scene probably takes, from the length of its text."""
    raw = [max(1.0, len(t.strip())) for t in texts]
    total = math.fsum(raw)
    return [w / total for w in raw]


def split(silences: Sequence[Silence], total: float, shares: Sequence[float]) -> list[float]:
    """Choose where each scene ends (all but the last), preferring pauses near the expected place.

    Uses dynamic programming so the cuts are the best set overall, always in order and at
    least ``MIN_SCENE`` apart.
    """
    n = len(shares)
    if n <= 1:
        return []
    speech = [s for s in silences if s.start > 0 and s.end < total]
    first = next((s.end for s in silences if s.start <= 0.01), 0.0)
    last = next((s.start for s in silences if s.end >= total - 0.01), total)
    span = max(last - first, 1e-6)
    expected: list[float] = []
    acc = 0.0
    for share in shares[:-1]:
        acc += share
        expected.append(first + span * acc)

    # Candidates: the middle of every pause, plus the expected point itself at a penalty.
    candidates = sorted(
        {(round(s.middle, 3), -LONG_PAUSE_BONUS * min(s.end - s.start, 1.0)) for s in speech}
        | {(round(e, 3), NO_PAUSE_PENALTY) for e in expected}
    )
    m = len(candidates)
    inf = float("inf")
    cost = [[inf] * m for _ in range(n - 1)]
    back = [[-1] * m for _ in range(n - 1)]
    for j, (c, pen) in enumerate(candidates):
        if c >= MIN_SCENE:
            cost[0][j] = abs(c - expected[0]) + pen
    for k in range(1, n - 1):
        best, best_i = inf, -1
        i = 0
        for j, (c, pen) in enumerate(candidates):
            # Any earlier cut at least MIN_SCENE before this one may come before it.
            while i < j and candidates[i][0] <= c - MIN_SCENE:
                if cost[k - 1][i] < best:
                    best, best_i = cost[k - 1][i], i
                i += 1
            if best_i >= 0:
                cost[k][j] = best + abs(c - expected[k]) + pen
                back[k][j] = best_i
    ends = [j for j in range(m) if candidates[j][0] <= total - MIN_SCENE]
    j = min(ends, key=lambda j: cost[n - 2][j], default=-1)
    if j < 0 or cost[n - 2][j] == inf:
        return [round(e, 2) for e in expected]
    cuts: list[float] = []
    for k in range(n - 2, -1, -1):
        cuts.append(candidates[j][0])
        j = back[k][j]
    return [round(c, 2) for c in reversed(cuts)]


def durations(cuts: Sequence[float], total: float) -> list[float]:
    """Scene lengths from the cut points and the length of the audio."""
    points = [0.0, *cuts, total]
    return [round(b - a, 2) for a, b in itertools.pairwise(points)]


def from_voiceover(
    tools: Tools,
    audio: Path,
    texts: Sequence[str],
    noise_db: float = NOISE_DB,
    min_silence: float = MIN_SILENCE,
) -> list[float]:
    """Scene lengths that follow the pauses in a voice-over."""
    total = duration(tools, audio)
    silences = detect_silences(tools, audio, total, noise_db, min_silence)
    return durations(split(silences, total, weights(texts)), total)
