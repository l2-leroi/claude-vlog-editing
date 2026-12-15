#!/usr/bin/env python3
"""Check the sound of a video that mixes more than one recording.

When the voice comes from one recording and the background from another (a
game or screen recording as a bed, b-roll with its own sound), two problems
slip through an edit:

  leak   speech inside a bed span. A screen recording often captures the
         microphone as well. While the bed plays in sync with the voice the two
         match and nobody notices, but a span taken from another moment plays a
         different sentence under the line. In a part with no voice, where the
         bed is louder, that sentence is plainly heard. `leak` lists the words
         spoken during each span.

         Best with --voice: the speaker's own recording (the camera or mic
         track) and --offset, the time the bed recording is ahead of it (bed
         time = voice time + offset). The clean voice is transcribed instead
         of the muffled copy in the bed. Without --voice the bed itself is
         transcribed, which misses short or quiet leaks and gets the words
         wrong. Pass --vad-model in both cases.

  match  a mixed segment that no longer says what it should. `match`
         transcribes the clip and scores it against the expected line (the
         share of matching words). A low score means speech leaking from the
         bed, a voice that turns muddy under the bed, or a cut that clips a
         word. A line re-recorded on another microphone sounded fine on its
         own and became unintelligible under the bed; only the mixed clip
         showed it. Run `match` on every segment of a mix before joining them.

Usage:
  check_mix.py leak <bed-recording> --span START END [--span START END ...]
                    [--voice <voice-recording> --offset SECONDS]
                    --model <ggml-model.bin> [--lang auto] [--vad-model <ggml-silero.bin>]
  check_mix.py match <clip> --text "the expected line" --model <ggml-model.bin>
                     [--lang auto] [--min-score 0.9]

--vad-model (whisper.cpp's Silero VAD model) keeps whisper from making up
words in music or engine noise, as it does on game audio. Listen to
the reported times before acting on them.

Exit status: 0 when everything passes, 1 when something is flagged.
Requires ffmpeg and whisper-cli (whisper.cpp) on PATH, like review_takes.py.
The model can also come from the WHISPER_MODEL environment variable. Nothing
leaves the machine. The report quotes words of a real recording, so keep it out
of this repository.
"""

import argparse
import difflib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_takes as rt  # noqa: E402

PAD = 0.5         # silence added around a clip: whisper is unreliable when speech starts at 0
MIN_P = 0.5       # mean token probability below which a heard word is ignored


def run(cmd):
    # -nostdin: from a background shell, ffmpeg can hang reading stdin
    if cmd[0] == "ffmpeg":
        cmd = [cmd[0], "-nostdin", *cmd[1:]]
    return subprocess.run(cmd, check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL)


def to_wav(src, wav, start=None, end=None):
    """Mono 16 kHz wav of src (or of start..end), with PAD seconds of silence on each side."""
    cut = []
    if start is not None:
        cut = ["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}"]
    ms = int(PAD * 1000)
    run(["ffmpeg", "-v", "error", "-y", *cut, "-i", str(src), "-vn", "-ac", "1", "-ar", str(rt.RATE),
         "-af", f"adelay={ms}:all=1,apad=pad_dur={PAD}", "-c:a", "pcm_s16le", str(wav)])


def heard(model, lang, wav, vad_model=None):
    """Words whisper hears in wav: text, start/end (s, without the padding) and confidence."""
    cmd = ["whisper-cli", "-m", str(model), "-l", lang, "-np", "-sns", "-ml", "1", "-sow", "-ojf"]
    preset = model.stem.removeprefix("ggml-").replace("-", ".")
    if preset in rt.DTW_PRESETS:
        cmd += ["-dtw", preset]
    if vad_model:
        cmd += ["--vad", "-vm", str(vad_model)]
    run(cmd + ["-f", str(wav)])
    data = json.loads(Path(str(wav) + ".json").read_text())
    words = []
    for seg in data.get("transcription", []):
        text = seg["text"].strip()
        probs = [t["p"] for t in seg.get("tokens", []) if not t["text"].startswith("[_")]
        if not text or text.startswith("[") or not probs:
            continue
        words.append({"text": text, "p": sum(probs) / len(probs),
                      "start": max(0.0, seg["offsets"]["from"] / 1000 - PAD),
                      "end": max(0.0, seg["offsets"]["to"] / 1000 - PAD)})
    return words


def language(model, lang, wav):
    return rt.detect_language(model, wav) if lang == "auto" else lang


def check_leak(args, tmp):
    flagged = False
    if (args.voice is None) != (args.offset is None):
        sys.exit("error: --voice and --offset go together")
    for i, (a, b) in enumerate(args.span):
        wav = tmp / f"span{i}.wav"
        if args.voice:   # the same moment in the speaker's own recording
            if a - args.offset < 0:
                sys.exit(f"error: span {rt.fmt(a)} starts before the voice recording (check --offset)")
            to_wav(args.voice, wav, a - args.offset, b - args.offset)
        else:
            to_wav(args.recording, wav, a, b)
        lang = language(args.model, args.lang, wav)
        words = [w for w in heard(args.model, lang, wav, args.vad_model) if w["p"] >= MIN_P]
        if words:
            flagged = True
            said = " ".join(w["text"] for w in words)
            print(f"LEAK   {rt.fmt(a)}–{rt.fmt(b)}  speech at {rt.fmt(min(b, a + words[0]['start']))}"
                  f"–{rt.fmt(min(b, a + words[-1]['end']))}: {said}")
        else:
            print(f"ok     {rt.fmt(a)}–{rt.fmt(b)}  no speech")
    if flagged:
        print("\nA span with speech plays that sentence under the line. Pick a span without it, "
              "lower the bed there, or keep the bed in sync with the voice.")
    return flagged


def check_match(args, tmp):
    wav = tmp / "clip.wav"
    to_wav(args.clip, wav)
    lang = language(args.model, args.lang, wav)
    words = heard(args.model, lang, wav)
    said = " ".join(w["text"] for w in words)
    want, got = rt.tokens(args.text), rt.tokens(said)
    score = difflib.SequenceMatcher(None, want, got, autojunk=False).ratio() if want else 0.0
    flagged = score < args.min_score
    print(f"{'FLAG' if flagged else 'ok'}   score {score:.2f} (pass at {args.min_score:.2f})")
    print(f"  expected: {args.text}")
    print(f"  heard:    {said or '(nothing)'}")
    if flagged:
        print("\nListen to the clip: speech leaking from the bed, a voice that gets lost under it, "
              "or a cut that clips a word all lower the score.")
    return flagged


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="check", required=True)
    for name in ("leak", "match"):
        p = sub.add_parser(name)
        p.add_argument("--model", type=Path, default=os.environ.get("WHISPER_MODEL"),
                       help="whisper.cpp ggml model (or set WHISPER_MODEL)")
        p.add_argument("--lang", default="auto")
        if name == "leak":
            p.add_argument("recording", type=Path, help="the recording the bed comes from")
            p.add_argument("--voice", type=Path, help="the speaker's own recording, in sync with the bed")
            p.add_argument("--offset", type=float, help="bed time minus voice time, in seconds")
            p.add_argument("--span", nargs=2, type=float, action="append", required=True,
                           metavar=("START", "END"), help="seconds; repeat for every span used")
            p.add_argument("--vad-model", type=Path, help="whisper.cpp Silero VAD model")
        else:
            p.add_argument("clip", type=Path, help="a mixed segment, as rendered")
            p.add_argument("--text", required=True, help="the line the segment should say")
            p.add_argument("--min-score", type=float, default=0.9)
    args = ap.parse_args()
    if not args.model:
        sys.exit("error: pass --model <ggml-model.bin> or set WHISPER_MODEL")
    with tempfile.TemporaryDirectory() as tmp:
        check = check_leak if args.check == "leak" else check_match
        sys.exit(1 if check(args, Path(tmp)) else 0)


if __name__ == "__main__":
    main()
