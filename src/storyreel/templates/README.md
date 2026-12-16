# {title}

Made with [storyreel](https://github.com/Thinuda-GIT/storyreel).

1. Put your pictures in `img/` and change `story.yaml`: one scene per picture, with the words for it.
2. Check it quickly:   storyreel preview
3. Make the video:     storyreel render
4. Upload text:        storyreel meta

To use your own voice, save it as `audio/voice.wav`, add `voiceover: audio/voice.wav` to
`story.yaml`, and run `storyreel timing --write` so each scene lasts as long as its sentence.
