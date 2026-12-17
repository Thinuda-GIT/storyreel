# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-17

### Added

- `storyreel init`, `render`, `preview`, `timing`, `captions`, `meta` and `doctor` commands.
- `story.yaml` with scenes, captions, voice-over, music, outro and upload text, checked with line numbers on mistakes.
- Smooth, eased zoom and pan moves using ffmpeg's `perspective` filter, and crossfades between scenes.
- Word-by-word and line captions, kept inside the platforms' safe area. Text is shaped with HarfBuzz and drawn with FreeType, so Sinhala and Tamil letters join on Windows, macOS and Linux with nothing extra to install. Built-in Noto Sans Sinhala Bold font.
- Scene lengths from the pauses in a voice-over, saved back into the story file with comments kept.
- Music ducked under the voice and the mix levelled to -14 LUFS.
- SRT and WebVTT export.
- Upload text for YouTube Shorts, TikTok, Instagram and Facebook, checked against limits in `limits.json` (last checked 2026-12-16).
- English and Sinhala example projects.

[Unreleased]: https://github.com/Thinuda-GIT/storyreel/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Thinuda-GIT/storyreel/releases/tag/v0.1.0
