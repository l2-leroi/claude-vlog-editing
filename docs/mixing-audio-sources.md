# Mixing audio from more than one recording

**English** · [Português (Brasil)](mixing-audio-sources.pt-BR.md)

Some videos take the voice from one recording and the background sound from another: a game or screen
recording under a talking head, or b-roll that keeps its own sound. The mix can then go wrong in ways that
are hard to hear while editing and easy to hear on a phone.

## What goes wrong

### The speaker's voice leaks from the background

Screen recorders often capture the microphone along with the game. While the background plays in sync with
the voice, the copy in the background says the same words and nobody notices. A span taken from another
moment carries a different sentence under the line, for example a hook over gameplay or an explanation with
the game on top. In a part with no voice, where the background plays louder, that sentence is plainly heard.

### A line from another microphone gets lost in the mix

A line recorded later on a different microphone can sound fine on its own and still turn unintelligible
under the background. In one edit, speech-to-text read the clip alone word for word and got 1 word in 10
once the game sound was under it. A re-take on the same microphone as the rest mixed cleanly.

## How to check

`scripts/check_mix.py` runs both checks on your machine with whisper.cpp.

**Before choosing background spans**, list the speech in each span you plan to use:

```bash
scripts/check_mix.py leak <bed-recording> --voice <voice-recording> --offset <seconds> \
  --span 12.0 15.5 --span 40.2 43.0 --model <ggml-model.bin> --vad-model <ggml-silero.bin>
```

`--offset` is how far the background recording is ahead of the voice recording: the same offset you used
to line them up (`bed time = voice time + offset`). The script transcribes the clean voice recording for
each span instead of the muffled copy in the background. Every span marked `LEAK` plays that sentence under
your line.

**After rendering each segment**, check that it still says its line:

```bash
scripts/check_mix.py match <segment.mov> --text "the line it should say" --model <ggml-model.bin>
```

A score below 0.9 means the segment no longer reads as the line, so listen to it. Check the mixed segment,
not the source clip: only the mix shows these problems.

## Rules of thumb

- Keep the background in sync with the voice whenever you can. A leak in sync repeats the same words and does
  no harm.
- When the background comes from another moment, use a span where the speaker is silent.
- In a part with no voice on top, never use a span with speech.
- If no clean span fits, lower the background further under that line.
- Record pick-up lines on the same microphone as the main take.

## Future work

Choosing clean spans, or ducking the background, automatically while rendering is tracked in
[issue #3](https://github.com/l2-leroi/claude-vlog-editing/issues/3).
