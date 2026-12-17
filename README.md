# storyreel

**Write your story in a text file, add your pictures and voice-over, and get a finished 9:16 video with word-by-word captions for YouTube Shorts, TikTok, Reels and Facebook. Everything runs on your own computer.**

[![CI](https://github.com/Thinuda-GIT/storyreel/actions/workflows/ci.yml/badge.svg)](https://github.com/Thinuda-GIT/storyreel/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Thinuda-GIT/storyreel)](https://github.com/Thinuda-GIT/storyreel/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

![The example story rendered in Sinhala: slow camera moves, a crossfade, and captions that light up word by word](docs/demo.gif)

## Why

Making short story videos by hand means lining up every caption, zoom and crossfade in a video editor, again for every video. storyreel turns that into a text file you can copy and change: one entry per scene, your pictures, and your voice. It finds where each sentence starts in the recording, draws the captions in any language (Sinhala and Tamil included, with letters that join correctly), and writes an MP4 that every platform accepts. No account, no upload, no API key.

## Features

- **One text file per video.** Scenes, captions, music and upload text live in `story.yaml`, so the next episode is copy, edit, render.
- **Captions that follow the voice.** Each word lights up as it is spoken, or whole lines show if you prefer. Text stays clear of the areas the apps cover with buttons.
- **Scenes timed from your voice-over.** `storyreel timing` finds the pauses between sentences and sets each scene's length to match.
- **Smooth camera moves.** Zoom in, zoom out and four pans, eased at both ends and sampled between pixels so slow moves do not wobble.
- **Sound ready for the platforms.** Background music gets quieter while you speak, and the mix is levelled to -14 LUFS.
- **Any language, any font.** A Sinhala and English font is built in; point `font:` at any `.ttf` or `.otf` for Tamil or anything else.
- **Upload text checked against the limits.** `storyreel meta` writes the title, description and hashtags for each platform and warns before you hit a limit.
- **Subtitle files too.** SRT and WebVTT with the same timing as the captions in the video.

## Quick start

You need [Python](https://www.python.org/downloads/) 3.10 or newer and [ffmpeg](https://ffmpeg.org/download.html) 4.3 or newer.

| System | Install ffmpeg |
| --- | --- |
| Windows | `winget install --id Gyan.FFmpeg`, then open a new terminal |
| macOS | `brew install ffmpeg` |
| Ubuntu or Debian | `sudo apt install ffmpeg` |

Install storyreel with [pipx](https://pipx.pypa.io/):

```sh
pipx install git+https://github.com/Thinuda-GIT/storyreel.git
```

Make the example video:

```sh
storyreel init my-video
cd my-video
storyreel preview
storyreel render
```

`preview` makes a half-size draft (`preview.mp4`) in a few seconds, and `render` makes the finished 1080x1920 video (`video.mp4`). Use `storyreel init my-video --lang si` for the example in Sinhala. `storyreel doctor` checks that ffmpeg and the text libraries are ready.

## Usage

### Commands

| Command | What it does |
| --- | --- |
| `storyreel init [FOLDER] [--lang en\|si] [--force]` | Make an example project with three pictures and a story file. |
| `storyreel preview [STORY] [-o FILE] [-v]` | Render a quick half-size draft to check timing and captions. |
| `storyreel render [STORY] [-o FILE] [-v] [--keep-temp]` | Render the finished video: H.264 High, yuv420p, AAC 192 kb/s, fast start. |
| `storyreel timing [STORY] [--audio FILE] [--write] [--noise DB] [--min-silence S]` | Fit each scene to its sentence in the voice-over. Shows the result; `--write` saves it. |
| `storyreel captions [STORY] [-o FILE.srt]` | Write `captions.srt` and `captions.vtt`. |
| `storyreel meta [STORY] [-o FOLDER] [--limits FILE]` | Write upload text for each platform into `upload/` and check it. Exits with 1 if something is over a limit. |
| `storyreel doctor` | Check that everything needed is installed. |

`STORY` is `story.yaml` in the current folder unless you give another file or folder. `-v` (`--verbose`) prints every ffmpeg command, so you can learn from them or run them yourself.

### The story file

```yaml
title: "The Last Battle"
resolution: 1080x1920 # 9:16. Use 1080x1350 for a 4:5 feed post
fps: 30
font: fonts/MyFont.ttf # optional; the built-in font covers Sinhala and English
voiceover: audio/voice.wav # optional
music: audio/bed.mp3 # optional; loops if shorter than the video
music_volume: 0.15
transition: 0.5 # crossfade in seconds; 0 for hard cuts
captions:
  mode: words # words | lines | none
  size: 72 # text size in pixels at 1080 wide
  color: "#FFFFFF"
  highlight: "#FFD400" # the word being spoken
  outline: 6
  position: lower # lower | middle | upper
  max_lines: 2
scenes:
  - image: img/01.jpg
    text: "Long ago, a king built a fortress on a rock."
    duration: 4.5 # optional with a voice-over
    motion: zoom_in # zoom_in | zoom_out | pan_left | pan_right | pan_up | pan_down | none
  - image: img/02.jpg
    text: "But his brother was coming."
    motion: pan_left
outro:
  text: "Follow for part 2"
  duration: 2
  image: img/end.jpg # optional; otherwise the last picture, blurred
meta:
  title: "The Last Battle, part 1" # optional; defaults to the title above
  description: "The story of a king, a rock and a brother."
  hashtags: [shorts, history, srilanka]
```

| Setting | Default | Notes |
| --- | --- | --- |
| `title` | required | Also the upload title unless `meta.title` is set. |
| `resolution` | `1080x1920` | Even numbers between 240 and 4320. |
| `fps` | `30` | 12 to 60. |
| `font` | built in | Noto Sans Sinhala Bold, which also has English letters. |
| `voiceover`, `music` | none | Any audio file ffmpeg can read: WAV, MP3, M4A, OGG. |
| `music_volume` | `0.15` | 0 to 1. While the voice speaks the music is lowered further. |
| `transition` | `0.5` | 0 to 2 seconds. Every scene must be longer than this. |
| `captions.mode` | `words` | `lines` shows whole lines without the highlight. |
| `captions.size` | `72` | 12 to 300, scaled for other widths. |
| `scenes[].duration` | see below | Seconds. |
| `scenes[].motion` | `zoom_in` | |
| `outro.duration` | `2` | |

Paths are relative to the story file. Pictures can be any shape: they are scaled and cropped to fill the frame, and phone photos are turned the right way up.

**How long each scene lasts.** If every scene has a `duration`, those are used. If not and there is a `voiceover`, the lengths follow the pauses in the recording (run `storyreel timing --write` to save and adjust them). Otherwise each scene gets a reading time from its text: about 15 letters a second, and at least 2 seconds.

**Mistakes are reported with the line number**, for example:

```text
Error: story.yaml:14: scene [2].motion input should be 'zoom_in', 'zoom_out', 'pan_left', 'pan_right', 'pan_up', 'pan_down' or 'none'.
Error: story.yaml:9: musik is not a setting storyreel knows. Check the spelling; the README lists every setting.
```

### Your own voice

1. Record the whole story in one take, with a short pause (about half a second) between scenes. Save it as `audio/voice.wav`.
2. Add `voiceover: audio/voice.wav` to `story.yaml`.
3. Run `storyreel timing`. It prints where each scene starts. If a cut is in the wrong place, try `--noise -35` for a noisy room, or `--min-silence 0.5` if it cuts at commas.
4. Run `storyreel timing --write` to save the lengths, then `storyreel preview`.

### Upload text

`storyreel meta` writes `upload/youtube.txt`, `tiktok.txt`, `instagram.txt` and `facebook.txt`, and checks them against [limits.json](src/storyreel/limits.json):

| Platform | Limits used | Notes |
| --- | --- | --- |
| YouTube Shorts | title 100 characters, description 5,000 bytes, 60 hashtags | Sinhala and Tamil letters take about 3 bytes each. With more than 60 hashtags YouTube ignores all of them. |
| TikTok | caption 2,200 characters | Some versions of the app allow 4,000. |
| Instagram Reels | caption 2,200 characters, 5 hashtags | Instagram lowered hashtags from 30 to 5 in December 2025. |
| Facebook Reels | 2,200 characters | Meta publishes no limit; 2,200 is a safe size. |

These were last checked on 16 December 2026. Platforms change them, so the file has a `last_checked` date, and you can pass your own file with `--limits`.

## How it works

```text
 story.yaml ──► check settings (line numbers on mistakes)
      │
      ├─ voice.wav ──► ffmpeg silencedetect ──► scene lengths
      │
      ├─ each picture ──► ffmpeg perspective (eased move) ──► scene clip
      │
      ├─ each caption ──► HarfBuzz (shaping) + FreeType ──► transparent PNGs
      │
      └─ ffmpeg: crossfade the clips, overlay the captions,
                 mix voice and music (ducked with sidechaincompress), loudnorm to -14 LUFS
                 ──► video.mp4 (H.264 High, AAC, +faststart)
```

- Caption text is shaped by HarfBuzz and drawn by FreeType. Both are installed with storyreel on Windows, macOS and Linux, so Sinhala and Tamil letters join correctly with nothing else to install. (Pillow can only do this with extra system libraries that its Windows and macOS builds lack.)
- Each scene's clip is one picture moved with ffmpeg's `perspective` filter, which samples between pixels. The common `zoompan` approach rounds to whole pixels, which makes slow moves wobble.
- The crossfade into a scene starts exactly when its narration starts, so captions and pictures stay in step with the voice.

![Four frames from the Sinhala example: three scenes with captions, and the outro card](docs/frames.png)

## FAQ

**"ffmpeg was not found".**
Install it (see Quick start) and open a new terminal. If it is installed somewhere unusual, set `STORYREEL_FFMPEG` and `STORYREEL_FFPROBE` to the full paths.

**Sinhala or Tamil letters look broken.**
Run `storyreel doctor`. If it says Sinhala letters join: NO, run `pipx reinstall storyreel`. For Tamil, set `font:` to a Tamil font such as Noto Sans Tamil, because the built-in font has only Sinhala and English letters. This is how the built-in font draws Sinhala:

![A Sinhala caption with joined letters, the highlighted word in yellow](docs/sinhala-caption.png)

**Captions break in the wrong places.**
Each new line in a scene's `text` starts a new caption, so you can choose the breaks yourself with YAML's `|` block style.

**Can it make the voice for me?**
Not yet. Offline text-to-speech is on the roadmap. Record your own voice, or use any text-to-speech tool and point `voiceover:` at its file.

**Is the music free to use?**
storyreel uses whatever file you give it. Use music you have the rights to, such as tracks from the YouTube Audio Library.

**How fast is it?**
On a 4-core cloud machine, the 14-second example renders at 1080x1920 in about 20 seconds, and the preview in about 6.

## Roadmap

Ideas being considered are tracked in [issues labelled `roadmap`](https://github.com/Thinuda-GIT/storyreel/issues?q=is%3Aissue+label%3Aroadmap): timing from an SRT file, right-to-left scripts, caption themes, rendering a whole folder of stories, and optional offline text-to-speech (Piper).

## Contributing

Bug reports, example stories and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License and credits

storyreel is [MIT](LICENSE) licensed. The built-in font is [Noto Sans Sinhala](https://github.com/notofonts/sinhala) Bold by the Noto Project Authors, under the [SIL Open Font License 1.1](src/storyreel/fonts/OFL.txt). Video work is done by [ffmpeg](https://ffmpeg.org/), text by [HarfBuzz](https://harfbuzz.github.io/) and [FreeType](https://freetype.org/) (through [uharfbuzz](https://github.com/harfbuzz/uharfbuzz) and [freetype-py](https://github.com/rougier/freetype-py)), and pictures by [Pillow](https://python-pillow.org/).
