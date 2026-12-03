#!/usr/bin/env python3
"""Make burned-in caption phrases from a video's speech.

Transcribes the video phrase by phrase (the same way as review_takes.py),
fixes words the transcriber gets wrong (names, brands), and groups the words
into short caption phrases timed to the speech. The output is JSON that
add_overlays.py renders as a `captions` item; edit the text by hand if needed.
The output is a transcript of the recording: write it next to the video, not
inside this repo.

Usage:
  make_captions.py <video> --model <ggml-model.bin> -o captions.json
                   [--lang auto] [--fix "Wrong=Right" ...]
                   [--max-words 4] [--max-chars 24]

--fix replaces whole words and keeps their timing. Both sides may hold several
words when they have the same count, e.g. --fix "da Cloud=do Claude".

Requires ffmpeg/ffprobe and whisper-cli on PATH, like review_takes.py. The
model can also come from the WHISPER_MODEL environment variable.
"""

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_takes as rt  # noqa: E402

FUNCTION_WORD = 2   # words this short read badly at the end of a caption
HOLD = 0.4          # how long a caption stays after its last word, before a pause
MIN_SHOW = 0.6      # a comma only ends a caption that was on screen this long


def split_word(text):
    """(leading punctuation, word, trailing punctuation)."""
    m = re.match(r"^([^\w]*)(.*?)([^\w%]*)$", text)
    return m.groups()


def apply_fixes(words, fixes):
    for fix in fixes:
        old, new = (side.split() for side in fix.split("=", 1))
        if len(old) != len(new):
            sys.exit(f"error: --fix '{fix}' needs the same number of words on both sides")
        i = 0
        while i <= len(words) - len(old):
            if all(split_word(words[i + j]["text"])[1] == old[j] for j in range(len(old))):
                for j, repl in enumerate(new):
                    lead, _, trail = split_word(words[i + j]["text"])
                    words[i + j]["text"] = lead + repl + trail
                i += len(old)
            else:
                i += 1


def transcribe_words(video, model, lang):
    work = Path(tempfile.mkdtemp(prefix="captions_"))
    try:
        wav = work / "audio16k.wav"
        rt.extract_audio(video, wav)
        samples = rt.read_samples(wav)
        duration = rt.probe_duration(video)
        chunks = rt.speech_chunks(wav, duration, -38, 0.35)
        lang = rt.detect_language(model, wav) if lang == "auto" else lang
        per_chunk = rt.transcribe(model, lang, rt.write_chunks(samples, chunks, work / "c"), chunks)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    words = []
    for (cs, ce), ws in zip(chunks, per_chunk):
        for w in ws:  # keep every word inside its own stretch of speech
            start = min(max(w["start"], cs), ce)
            words.append({"text": w["text"], "start": start,
                          "end": min(max(w["end"], start), ce)})
    return words


def group(words, max_words, max_chars):
    """Split words into caption phrases at sentence ends, commas, pauses and length."""
    phrases, cur = [], []
    for w in words:
        if cur:
            prev = cur[-1]
            too_long = (len(cur) >= max_words
                        or len(" ".join(x["text"] for x in cur + [w])) > max_chars)
            # a full stop ends a caption; a trailing "..." is a hesitation
            sentence = re.search(r"(?<![.…])[.!?]$", prev["text"])
            comma = (prev["text"].endswith(",") and len(cur) >= 2
                     and prev["end"] - cur[0]["start"] >= MIN_SHOW)
            pause = w["start"] - prev["end"] > 0.5
            if too_long or sentence or comma or pause:
                carry = []
                if too_long and not sentence and len(cur) > 1 \
                        and len(split_word(cur[-1]["text"])[1]) <= FUNCTION_WORD:
                    carry = [cur.pop()]  # don't end a caption on "de", "a", "o"...
                phrases.append(cur)
                cur = carry
        cur.append(w)
    if cur:
        phrases.append(cur)

    out = []
    for i, ph in enumerate(phrases):
        text = " ".join(w["text"] for w in ph)
        text = re.sub(r"(\.\.\.|…|[,.;:])+$", "", text).strip()
        start = ph[0]["start"]
        nxt = phrases[i + 1][0]["start"] if i + 1 < len(phrases) else None
        end = ph[-1]["end"] + HOLD
        if nxt is not None:
            end = nxt if nxt - ph[-1]["end"] < HOLD + 0.25 else min(end, nxt)
        out.append({"text": text, "start": round(start, 3),
                    "end": round(max(end, start + 0.3), 3)})
    for a, b in zip(out, out[1:]):  # never overlap
        a["end"] = min(a["end"], b["start"])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video", type=Path)
    ap.add_argument("-o", "--output", required=True, type=Path)
    ap.add_argument("--model", type=Path, default=os.environ.get("WHISPER_MODEL"))
    ap.add_argument("--lang", default="auto")
    ap.add_argument("--fix", action="append", default=[],
                    help='"Wrong=Right", repeatable; both sides may be several words')
    ap.add_argument("--max-words", type=int, default=4)
    ap.add_argument("--max-chars", type=int, default=24)
    args = ap.parse_args()
    if not args.model or not Path(args.model).expanduser().is_file():
        sys.exit("error: pass --model <ggml-model.bin> or set WHISPER_MODEL")

    words = transcribe_words(args.video.expanduser(), Path(args.model).expanduser(), args.lang)
    apply_fixes(words, args.fix)
    phrases = group(words, args.max_words, args.max_chars)
    args.output.expanduser().write_text(
        json.dumps({"phrases": phrases}, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(words)} words -> {len(phrases)} captions: {args.output}")


if __name__ == "__main__":
    main()
