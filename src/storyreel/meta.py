"""Upload text for each platform, checked against the platform's limits."""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any, Literal

from .config import Story

Count = Literal["chars", "utf16", "bytes"]


@dataclass(frozen=True)
class Platform:
    """One platform's limits for upload text."""

    key: str
    name: str
    text_max: int
    count: Count = "chars"
    title_max: int | None = None
    title_visible: int | None = None
    text_visible: int | None = None
    hashtags_max: int | None = None
    note: str = ""


@dataclass(frozen=True)
class Limits:
    """All platforms, and when their limits were last checked."""

    last_checked: str
    platforms: tuple[Platform, ...]


@dataclass(frozen=True)
class Finding:
    """A problem with one platform's text. Errors would be rejected; warnings are advice."""

    platform: str
    level: Literal["error", "warning"]
    message: str


def load_limits(path: Path | None = None) -> Limits:
    """The limits shipped with storyreel, or your own file in the same format."""
    if path is None:
        text = (resources.files("storyreel") / "limits.json").read_text(encoding="utf-8")
    else:
        text = path.read_text(encoding="utf-8")
    data: dict[str, Any] = json.loads(text)
    platforms = tuple(Platform(**p) for p in data["platforms"])
    return Limits(str(data["last_checked"]), platforms)


def length(text: str, count: Count) -> int:
    """Length of text the way a platform counts it."""
    if count == "bytes":
        return len(text.encode("utf-8"))
    if count == "utf16":
        return len(text.encode("utf-16-le")) // 2
    return len(text)


def hashtag(tag: str) -> str | None:
    """A tag as a hashtag (``#tag``), or None if it has characters hashtags cannot hold."""
    word = tag.strip().lstrip("#").replace(" ", "")
    if not word:
        return None
    for ch in word:
        if ch != "_" and unicodedata.category(ch)[0] not in "LMN":
            return None
    return "#" + word


def hashtags(tags: list[str]) -> tuple[list[str], list[str]]:
    """Clean hashtags and the tags that could not be used. Duplicates are dropped."""
    good: list[str] = []
    bad: list[str] = []
    seen: set[str] = set()
    for t in tags:
        h = hashtag(t)
        if h is None:
            bad.append(t)
        elif h.casefold() not in seen:
            seen.add(h.casefold())
            good.append(h)
    return good, bad


def compose(story: Story, platform: Platform) -> tuple[str | None, str]:
    """The title (if the platform has one) and the description for a platform."""
    title = (story.meta.title or story.title).strip()
    tags, _ = hashtags(story.meta.hashtags)
    if platform.hashtags_max is not None and len(tags) > platform.hashtags_max and platform.key != "youtube":
        tags = tags[: platform.hashtags_max]
    parts = [story.meta.description.strip(), " ".join(tags)]
    if platform.title_max is None:
        parts.insert(0, title)
        return None, "\n\n".join(p for p in parts if p)
    return title, "\n\n".join(p for p in parts if p)


def check(story: Story, limits: Limits) -> list[Finding]:
    """Everything that would be cut off, rejected or hidden on each platform."""
    found: list[Finding] = []
    _, bad = hashtags(story.meta.hashtags)
    for b in bad:
        found.append(Finding("all", "error", f"'{b}' cannot be a hashtag: use only letters, numbers and _."))
    all_tags, _ = hashtags(story.meta.hashtags)
    for p in limits.platforms:
        title, text = compose(story, p)
        if title is not None and p.title_max is not None:
            n = length(title, "chars")
            if n > p.title_max:
                found.append(Finding(p.key, "error", f"title is {n} characters; the limit is {p.title_max}."))
            elif p.title_visible and n > p.title_visible:
                found.append(
                    Finding(p.key, "warning", f"title is {n} characters; only about {p.title_visible} show in search.")
                )
        n = length(text, p.count)
        unit = {"chars": "characters", "utf16": "characters", "bytes": "bytes"}[p.count]
        if n > p.text_max:
            found.append(Finding(p.key, "error", f"description is {n} {unit}; the limit is {p.text_max}."))
        if p.text_visible:
            first = text.split("\n", 1)[0]
            if length(first, "chars") > p.text_visible:
                found.append(
                    Finding(
                        p.key,
                        "warning",
                        f"only the first {p.text_visible} characters show before 'more'; put the hook first.",
                    )
                )
        if p.hashtags_max is not None and len(all_tags) > p.hashtags_max:
            if p.key == "youtube":
                found.append(
                    Finding(
                        p.key, "error", f"{len(all_tags)} hashtags; more than {p.hashtags_max}, YouTube ignores all."
                    )
                )
            else:
                found.append(
                    Finding(
                        p.key,
                        "warning",
                        f"{len(all_tags)} hashtags; only the first {p.hashtags_max} are used for {p.name}.",
                    )
                )
    return found


def write(story: Story, limits: Limits, folder: Path) -> list[Path]:
    """Write one text file per platform, ready to copy into the upload page."""
    folder.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for p in limits.platforms:
        title, text = compose(story, p)
        body = f"Title:\n{title}\n\nDescription:\n{text}\n" if title is not None else f"{text}\n"
        path = folder / f"{p.key}.txt"
        path.write_text(body, encoding="utf-8", newline="\n")
        paths.append(path)
    return paths
