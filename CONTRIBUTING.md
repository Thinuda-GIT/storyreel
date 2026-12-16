# Contributing to storyreel

Thanks for wanting to help! Bug reports, example stories, docs fixes and code are all welcome.

## Set up

You need Python 3.10 or newer and ffmpeg 4.3 or newer (see the README for how to install it).

```sh
git clone https://github.com/Thinuda-GIT/storyreel.git
cd storyreel
python -m venv .venv
.venv/bin/pip install -e ".[dev]"        # Windows: .venv\Scripts\pip install -e ".[dev]"
.venv/bin/storyreel doctor
```

Useful commands (with the virtual environment active):

| Command | What it does |
| --- | --- |
| `pytest` | All tests with coverage. Tests that need ffmpeg are skipped when it is missing. |
| `pytest tests/test_render.py -k smoke` | Render a 3-second video and check it with ffprobe |
| `ruff check .` | Lint |
| `ruff format .` | Format |
| `mypy` | Type check (strict) |

## Layout

| File | What is in it |
| --- | --- |
| `src/storyreel/config.py` | The `story.yaml` format, checks with line numbers, saving durations back. |
| `src/storyreel/ffmpeg.py` | Finding and running ffmpeg and ffprobe, progress, errors. |
| `src/storyreel/motion.py` | Camera moves as `perspective` filter expressions. |
| `src/storyreel/captions.py` | Caption layout, timing, pictures, SRT and WebVTT. |
| `src/storyreel/audio.py` | The sound filter graph: ducking and loudness. |
| `src/storyreel/timing.py` | Finding pauses in a voice-over and choosing where scenes end. |
| `src/storyreel/meta.py` and `limits.json` | Upload text and platform limits. |
| `src/storyreel/render.py` | Putting it all together. |
| `src/storyreel/sample.py` and `templates/` | The example project made by `init`. |
| `src/storyreel/cli.py` | The commands. |

## Rules for changes

- **No network calls and no API keys.** storyreel runs entirely on the user's computer.
- **ffmpeg is called as a program**, with arguments as a list (never through a shell). Add a test for any new filter graph, and keep `-v` printing the commands.
- **Platform limits change.** Update `limits.json` and its `last_checked` date together, with a link to where you checked in the pull request.
- **Complex scripts must keep working.** If you change caption drawing, check a Sinhala sample (`storyreel init x --lang si`) and attach a frame to the pull request.
- Error messages say what went wrong and what to do next, with the line number when it is about the story file.

## Pull requests

1. Create a branch: `git checkout -b feat/my-change`.
2. Make your change with tests. CI runs them on Windows, macOS and Linux with ffmpeg installed.
3. Run `ruff check .`, `ruff format --check .`, `mypy` and `pytest`.
4. Add a line to `CHANGELOG.md` under "Unreleased".
5. Open a pull request and fill in the template.

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
