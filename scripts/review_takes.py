#!/usr/bin/env python3
"""Transcribe a talking-head clip and flag the speaker's mistakes before cutting.

The audio is split on pauses and every phrase is transcribed locally with
whisper.cpp (`whisper-cli`), with a time for each word. Transcribing phrase by
phrase keeps repeated words that a whole-file pass tends to merge away.
Each sentence is then checked for:

  retake       the same opening is spoken again a few seconds later; the
               earlier attempt and everything up to the new one is cut, even
               when the restart happens in the middle of a phrase
  false start  a sentence that trails off ("...") and is never redone
  stutter      a word or short group of words repeated back to back
  long pause   tightened in the edit list
  cut-off end  the recording stops while the speaker is still talking

Output folder (default: `<video-dir>/<video-stem>_review/`):

  review.md    every sentence with its time and a KEEP/CUT mark, for a human
  edit.json    the segments to keep; edit it if needed, then render it with
               scripts/render_cut.py

Nothing leaves the machine. The output holds a transcript of a real recording,
so keep it out of this repository.

Usage:
  review_takes.py <video> --model <ggml-model.bin> [--lang auto] [--out <dir>]

Requires ffmpeg/ffprobe and whisper-cli (whisper.cpp) on PATH. The model can
also come from the WHISPER_MODEL environment variable.
"""

import argparse
import array
import difflib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import wave
from pathlib import Path

RATE = 16000
FRAME = 0.01           # loudness envelope resolution (s)
CHUNK_PAD = 0.08       # audio kept around each phrase when transcribing it
RETAKE_WINDOW = 30.0   # a retake must start within this many seconds
END_GUARD = 0.15       # speech this close to the end means the take is cut off
DTW_PRESETS = {"tiny", "tiny.en", "base", "base.en", "small", "small.en", "medium",
               "medium.en", "large.v1", "large.v2", "large.v3", "large.v3.turbo"}


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def fmt(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


# --- audio ---------------------------------------------------------------

def probe_duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)]).stdout
    return float(out.strip())


def extract_audio(video, wav):
    run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vn", "-ac", "1",
         "-ar", str(RATE), "-c:a", "pcm_s16le", str(wav)])


def read_samples(wav):
    with wave.open(str(wav)) as src:
        samples = array.array("h", src.readframes(src.getnframes()))
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def envelope(samples):
    """Loudness in dBFS for every FRAME of audio."""
    n = int(RATE * FRAME)
    env = []
    for i in range(0, len(samples) - n + 1, n):
        block = samples[i:i + n]
        rms = math.sqrt(sum(x * x for x in block) / n) / 32768
        env.append(20 * math.log10(rms) if rms > 0 else -120.0)
    return env


def snap(env, t, before=0.25, after=0.15):
    """Move a cut point to the quietest moment near t (the gap between words)."""
    a = max(1, int((t - before) / FRAME))
    b = min(len(env) - 2, int((t + after) / FRAME))
    if a > b:
        return t
    best = min(range(a, b + 1),
               key=lambda i: (env[i - 1] + env[i] + env[i + 1]) / 3
               + 20 * abs(i * FRAME - t))
    return (best + 0.5) * FRAME


def speech_chunks(wav, duration, noise_db, min_silence):
    """(start, end) of every stretch of speech between pauses."""
    err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav), "-af",
               f"silencedetect=noise={noise_db}dB:d={min_silence}",
               "-f", "null", "-"]).stderr
    starts = [max(0.0, float(x)) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    ends += [duration] * (len(starts) - len(ends))  # trailing silence
    chunks, t = [], 0.0
    for s, e in zip(starts, ends):
        if s - t >= 0.12:
            chunks.append((t, s))
        t = e
    if duration - t >= 0.12:
        chunks.append((t, duration))
    return chunks


def write_chunks(samples, chunks, folder):
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, (s, e) in enumerate(chunks):
        a, b = int(max(0.0, s - CHUNK_PAD) * RATE), int((e + CHUNK_PAD) * RATE)
        path = folder / f"{i:04d}.wav"
        with wave.open(str(path), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes(samples[a:b].tobytes())
        paths.append(path)
    return paths


# --- transcription -------------------------------------------------------

def detect_language(model, wav):
    res = subprocess.run(["whisper-cli", "-m", str(model), "-dl", "-f", str(wav)],
                         capture_output=True, text=True)
    m = re.search(r"auto-detected language: (\w+)", res.stderr + res.stdout)
    return m.group(1) if m else "en"


def transcribe(model, lang, paths, chunks):
    """Words with absolute times for every chunk, in one whisper-cli run."""
    cmd = ["whisper-cli", "-m", str(model), "-l", lang, "-np", "-sns",
           "-ml", "1", "-sow", "-ojf"]
    preset = model.stem.removeprefix("ggml-").replace("-", ".")
    if preset in DTW_PRESETS:
        cmd += ["-dtw", preset]  # better word times
    for p in paths:
        cmd += ["-f", str(p)]
    run(cmd)
    result = []
    for p, (s, _) in zip(paths, chunks):
        offset = max(0.0, s - CHUNK_PAD)
        data = json.loads(Path(str(p) + ".json").read_text())
        words = []
        for seg in data.get("transcription", []):
            text = seg["text"].strip()
            if not text or text.startswith("["):
                continue
            words.append({"start": offset + seg["offsets"]["from"] / 1000,
                          "end": offset + seg["offsets"]["to"] / 1000, "text": text})
        result.append(words)
    return result


def tokens(text, fold=True):
    """Lower-case words; `fold` also drops accents so "quando" and "quândo" match."""
    t = text.lower()
    if fold:
        t = unicodedata.normalize("NFKD", t)
        t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"[^\W_]+%?", t)


def sentences(chunks, words_per_chunk, env):
    """Split every chunk into sentences; a sentence is the unit that gets cut."""
    units = []
    for ci, ((cs, ce), words) in enumerate(zip(chunks, words_per_chunk)):
        groups, cur = [], []
        for w in words:
            cur.append(w)
            if re.search(r"([.!?]|\.\.\.|…)[\"')]*$", w["text"]):
                groups.append(cur)
                cur = []
        if cur:
            groups.append(cur)
        merged = []  # "Second, valuation." is too short to compare: join it to what follows
        for g in groups:
            if merged and len(tokens(" ".join(w["text"] for w in merged[-1]))) < 3:
                merged[-1] = merged[-1] + g
            else:
                merged.append(g)
        for k, g in enumerate(merged):
            text = " ".join(w["text"] for w in g)
            units.append({
                "chunk": ci, "text": text, "tokens": tokens(text),
                "start": cs if k == 0 else snap(env, g[0]["start"]),
                "end": ce if k == len(merged) - 1 else g[-1]["end"],
                "words": g, "status": "KEEP", "notes": [],
            })
        if not merged:
            units.append({"chunk": ci, "text": "", "tokens": [], "start": cs, "end": ce,
                          "words": [], "status": "KEEP", "notes": []})
    for u, nxt in zip(units, units[1:]):
        if nxt["chunk"] == u["chunk"]:
            u["end"] = nxt["start"]
    return units


# --- review --------------------------------------------------------------

def same_opening(a, b):
    """True when sentence b restarts sentence a (not just one shared word)."""
    n = min(6, len(a))
    if n < 3 or not b or a[0] != b[0]:
        return False
    blocks = difflib.SequenceMatcher(None, a[:n], b[:n + 3]).get_matching_blocks()
    covered = sum(m.size for m in blocks) / n
    shared = set(a[:n]) & set(b[:n + 3])
    return covered >= 0.7 and any(len(w) >= 4 for w in shared)


def similar(x, y):
    return x == y or (min(len(x), len(y)) >= 3 and abs(len(x) - len(y)) <= 2
                      and (x.startswith(y) or y.startswith(x)))


def stutters(tok, limit):
    """Words or groups of up to 3 words said twice in a row, starting before `limit`."""
    found = []
    for k in (1, 2, 3):
        for p in range(min(limit, len(tok) - 2 * k + 1)):
            a, b = tok[p:p + k], tok[p + k:p + 2 * k]
            if (a == b) if k == 1 else all(similar(x, y) for x, y in zip(a, b)):
                found.append(" ".join(tok[p:p + 2 * k]))
    return found


def review(units, duration):
    """Mark the sentences to cut. Returns (cut intervals, mistakes)."""
    cuts, mistakes = [], []
    n = len(units)
    for i in range(n):
        if units[i]["status"] == "CUT":  # already inside a dropped attempt
            continue
        for j in range(i + 1, n):
            if units[j]["start"] - units[i]["start"] > RETAKE_WINDOW:
                break
            if same_opening(units[i]["tokens"], units[j]["tokens"]):
                for k in range(i, j):
                    units[k]["status"] = "CUT"
                    units[k]["notes"].append(f"retake, redone in #{j + 1}")
                cuts.append((units[i]["start"], units[j]["start"]))
                mistakes.append(("retake", units[i]["start"], units[j]["start"],
                                 f"#{i + 1}" + (f"-#{j}" if j - 1 > i else "")
                                 + f" said again in #{j + 1}"))
                break

    for i, u in enumerate(units):
        if u["status"] != "KEEP":
            continue
        if re.search(r"(\.\.\.|…)\s*$", u["text"]):
            u["notes"].append("trails off: possible false start, check it")
            mistakes.append(("false start", u["start"], u["end"], f"#{i + 1}"))
        # Accents matter here: Portuguese "e é" ("and it is") is not a stutter.
        own = tokens(u["text"], fold=False)
        nxt = tokens(units[i + 1]["text"], fold=False) \
            if i + 1 < n and units[i + 1]["status"] == "KEEP" else []
        for s in stutters(own + nxt[:3], len(own)):
            u["notes"].append(f'stutter: "{s}", check it by ear')
            mistakes.append(("stutter", u["start"], u["end"], f'#{i + 1} "{s}"'))
            break

    # A recording that stops mid-word. Only flagged: the transcriber tends to
    # complete the missing words, so their times can't be trusted for a cut.
    last = units[-1] if units else None
    if last and duration - last["end"] < END_GUARD:
        last["notes"].append("recording stops mid-speech: the last words may be missing "
                             "even if they appear here")
        mistakes.append(("cut-off end", last["start"], duration,
                         f"#{len(units)}: record the line again, or end edit.json on the "
                         "last whole word (check by ear)"))
    return cuts, mistakes


def keep_pieces(chunks, cuts):
    """Speech left after removing the cut intervals, with where each edge lies."""
    pieces = []
    for ci, (s, e) in enumerate(chunks):
        parts = [(s, e, True, True)]  # (start, end, start at pause?, end at pause?)
        for cs, ce in cuts:
            new = []
            for a, b, ea, eb in parts:
                if ce <= a or cs >= b:
                    new.append((a, b, ea, eb))
                    continue
                if cs > a:
                    new.append((a, cs, ea, False))
                if ce < b:
                    new.append((ce, b, False, eb))
            parts = new
        pieces += [{"chunk": ci, "start": a, "end": b, "pause_start": ea, "pause_end": eb}
                   for a, b, ea, eb in parts if b - a > 0.05]
    return pieces


def build_segments(chunks, pieces, duration, max_pause, keep_pause):
    """Join kept speech into segments, tightening long pauses."""
    tail_pad, head_pad = keep_pause * 0.55, keep_pause * 0.45
    segments, pauses, prev = [], 0, None
    for p in pieces:
        ci = p["chunk"]
        prev_end = chunks[ci - 1][1] if ci else 0.0
        next_start = chunks[ci + 1][0] if ci + 1 < len(chunks) else duration
        head = min(head_pad, (p["start"] - prev_end) / 2 if ci else p["start"]) \
            if p["pause_start"] else 0.0
        tail = min(tail_pad, (next_start - p["end"]) / 2 if ci + 1 < len(chunks)
                   else duration - p["end"]) if p["pause_end"] else 0.0
        start, end = p["start"] - head, p["end"] + tail
        adjacent = (prev is not None and prev["chunk"] == ci - 1
                    and prev["pause_end"] and p["pause_start"])
        if adjacent and p["start"] - prev["end"] <= max_pause:
            segments[-1]["end"] = end
        else:
            pauses += adjacent
            segments.append({"start": start, "end": end})
        prev = p
    return [{"start": round(s["start"], 3), "end": round(s["end"], 3)} for s in segments], pauses


def write_review(path, video, duration, units, mistakes, segments, pauses):
    kept = sum(s["end"] - s["start"] for s in segments)
    lines = [f"# Take review: {video.name}", "",
             f"Source {fmt(duration)} · kept {fmt(kept)} · cut {duration - kept:.1f} s · "
             f"{len(segments)} segments · {pauses} long pauses tightened", "",
             "## Mistakes found", ""]
    if mistakes:
        lines += ["| Kind | From | To | Where |", "| --- | --- | --- | --- |"]
        lines += [f"| {k} | {fmt(a)} | {fmt(b)} | {w} |"
                  for k, a, b, w in sorted(mistakes, key=lambda m: m[1])]
    else:
        lines.append("None.")
    lines += ["", "## Transcript", "",
              "| # | Start | Mark | Text | Notes |", "| --- | --- | --- | --- | --- |"]
    for i, u in enumerate(units):
        text = u["text"].replace("|", "\\|") or "_(no speech recognised)_"
        lines.append(f"| {i + 1} | {fmt(u['start'])} | {u['status']} | {text} | "
                     f"{'; '.join(u['notes'])} |")
    lines += ["", "Transcription is automatic and can guess words, most of all at the "
              "edges of a phrase and at a cut-off end. Check the flagged rows by ear, "
              "fix `edit.json` if needed, then render it.", ""]
    path.write_text("\n".join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video", type=Path)
    ap.add_argument("--model", type=Path, default=os.environ.get("WHISPER_MODEL"),
                    help="whisper.cpp ggml model (or set WHISPER_MODEL)")
    ap.add_argument("--lang", default="auto", help="spoken language, e.g. pt, en (default: auto)")
    ap.add_argument("--out", type=Path, help="output folder")
    ap.add_argument("--noise-db", type=float, default=-38, help="silence threshold (dB)")
    ap.add_argument("--min-silence", type=float, default=0.35,
                    help="shortest pause that splits two phrases (s)")
    ap.add_argument("--max-pause", type=float, default=0.6,
                    help="pauses longer than this are tightened (s)")
    ap.add_argument("--keep-pause", type=float, default=0.35,
                    help="length a tightened pause is cut down to (s)")
    args = ap.parse_args()
    if not args.model or not Path(args.model).expanduser().is_file():
        sys.exit("error: pass --model <ggml-model.bin> or set WHISPER_MODEL")
    model = Path(args.model).expanduser()
    video = args.video.expanduser().resolve()
    out = (args.out or video.with_name(video.stem + "_review")).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    duration = probe_duration(video)
    work = Path(tempfile.mkdtemp(prefix="review_takes_"))  # audio, deleted at the end
    try:
        wav = work / "audio16k.wav"
        print(f"extracting audio from {video.name} ({fmt(duration)})")
        extract_audio(video, wav)
        samples = read_samples(wav)
        env = envelope(samples)
        chunks = speech_chunks(wav, duration, args.noise_db, args.min_silence)
        lang = detect_language(model, wav) if args.lang == "auto" else args.lang
        print(f"transcribing {len(chunks)} phrases (language: {lang})")
        words = transcribe(model, lang, write_chunks(samples, chunks, work / "chunks"), chunks)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    units = sentences(chunks, words, env)
    cuts, mistakes = review(units, duration)
    segments, pauses = build_segments(chunks, keep_pieces(chunks, cuts), duration,
                                      args.max_pause, args.keep_pause)

    write_review(out / "review.md", video, duration, units, mistakes, segments, pauses)
    (out / "edit.json").write_text(json.dumps(
        {"source": str(video), "duration": duration, "segments": segments},
        indent=2) + "\n")
    kept = sum(s["end"] - s["start"] for s in segments)
    print(f"{len(mistakes)} issues flagged · {fmt(duration)} -> {fmt(kept)}")
    print(f"review: {out / 'review.md'}")
    print(f"edit list: {out / 'edit.json'}")


if __name__ == "__main__":
    main()
