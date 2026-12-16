from __future__ import annotations

import json
from pathlib import Path

import pytest

from storyreel import meta
from storyreel.config import Meta, Scene, Story


def story(**kw: object) -> Story:
    return Story(title="The Last Battle", scenes=[Scene(image="a.png")], meta=Meta(**kw))  # type: ignore[arg-type]


def test_shipped_limits_have_a_date() -> None:
    limits = meta.load_limits()
    assert limits.last_checked >= "2026-01-01"
    assert [p.key for p in limits.platforms] == ["youtube", "tiktok", "instagram", "facebook"]
    insta = next(p for p in limits.platforms if p.key == "instagram")
    assert insta.hashtags_max == 5


def test_own_limits_file(tmp_path: Path) -> None:
    path = tmp_path / "limits.json"
    path.write_text(
        json.dumps({"last_checked": "2030-01-01", "platforms": [{"key": "x", "name": "X", "text_max": 10}]})
    )
    limits = meta.load_limits(path)
    assert limits.last_checked == "2030-01-01" and limits.platforms[0].count == "chars"


def test_length_counts_like_the_platform() -> None:
    si = "\u0d9a\u0dad\u0dcf"  # three Sinhala code points
    assert meta.length(si, "chars") == 3
    assert meta.length(si, "bytes") == 9
    assert meta.length("\U0001f600", "utf16") == 2


@pytest.mark.parametrize(
    ("tag", "want"),
    [
        ("shorts", "#shorts"),
        ("#Sri Lanka", "#SriLanka"),
        ("\u0d9a\u0dad\u0dcf", "#\u0d9a\u0dad\u0dcf"),
        ("a-b", None),
        ("#", None),
    ],
)
def test_hashtag(tag: str, want: str | None) -> None:
    assert meta.hashtag(tag) == want


def test_hashtags_drop_duplicates_and_report_bad_ones() -> None:
    assert meta.hashtags(["Shorts", "#shorts", "bad!"]) == (["#Shorts"], ["bad!"])


def test_compose() -> None:
    limits = meta.load_limits()
    yt, tt = limits.platforms[0], limits.platforms[1]
    s = story(description="Part one.", hashtags=["shorts", "history"])
    assert meta.compose(s, yt) == ("The Last Battle", "Part one.\n\n#shorts #history")
    assert meta.compose(s, tt) == (None, "The Last Battle\n\nPart one.\n\n#shorts #history")


def test_instagram_gets_only_five_hashtags() -> None:
    limits = meta.load_limits()
    insta = next(p for p in limits.platforms if p.key == "instagram")
    _, text = meta.compose(story(hashtags=[f"t{i}" for i in range(8)]), insta)
    assert text.count("#") == 5


def test_check_finds_problems() -> None:
    limits = meta.load_limits()
    s = Story(
        title="T" * 101,
        scenes=[Scene(image="a.png")],
        meta=Meta(description="\u0d9a" * 1700, hashtags=[f"t{i}" for i in range(61)] + ["no-way"]),
    )
    found = meta.check(s, limits)
    errors = {(f.platform, f.message.split(";")[0]) for f in found if f.level == "error"}
    assert ("youtube", "title is 101 characters") in errors
    assert any(p == "youtube" and m.startswith("description is 5") and m.endswith("bytes") for p, m in errors)
    assert any(f.platform == "all" and "no-way" in f.message for f in found)
    assert ("youtube", "61 hashtags") in errors
    assert not any(f.platform == "tiktok" and f.level == "error" for f in found)
    assert any(f.platform == "instagram" and "first 5" in f.message for f in found)
    assert any(f.platform == "tiktok" and "before 'more'" in f.message for f in found)


def test_check_title_visible_warning() -> None:
    found = meta.check(story(), meta.load_limits())
    assert found == []
    long = Story(title="A" * 80, scenes=[Scene(image="a.png")])
    assert any("show in search" in f.message for f in meta.check(long, meta.load_limits()))


def test_write(tmp_path: Path) -> None:
    paths = meta.write(story(description="Hi", hashtags=["a"]), meta.load_limits(), tmp_path / "up")
    assert [p.name for p in paths] == ["youtube.txt", "tiktok.txt", "instagram.txt", "facebook.txt"]
    assert paths[0].read_text(encoding="utf-8") == "Title:\nThe Last Battle\n\nDescription:\nHi\n\n#a\n"
    assert paths[1].read_text(encoding="utf-8") == "The Last Battle\n\nHi\n\n#a\n"
