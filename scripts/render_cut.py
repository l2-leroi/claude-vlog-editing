#!/usr/bin/env python3
"""Render one or more edit lists (from review_takes.py) into a finished video.

Edit lists are played in the order given, so a re-recorded line (a pick-up)
can replace a part of the main take:

  render_cut.py main_review/edit.json pickup_review/edit.json -o final.mp4

What it does:
  - cuts every segment and joins them, with a short audio fade at each cut
  - punches in on every other segment (--zoom) so jump cuts read as camera cuts
  - matches the loudness of each pick-up clip to the ~10 s that play right
    before it, sets the whole video to --lufs and limits the peaks (fixed
    gain, no level riding)
  - conforms every clip to the first one's size and frame rate
  - can hold the last frame for a moment (--hold-end)
  - encodes H.264/AAC and drops the source metadata (dates, device, location)

Requires ffmpeg and ffprobe on PATH.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

FADE = 0.015      # audio fade at every cut, to avoid clicks
END_FADE = 0.08   # audio fade at the very end
MATCH_SPAN = 10.0  # seconds before a pick-up that its level is matched to
PEAK_DB = -1.5     # peak limit (dBFS)


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def probe_video(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=width,height,r_frame_rate", "-of", "json", str(path)]).stdout
    s = json.loads(out)["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return s["width"], s["height"], f"{num}/{den}"


def load(edit_lists):
    """Flatten the edit lists into (input index, start, end) in play order."""
    sources, segments = [], []
    for path in edit_lists:
        data = json.loads(Path(path).expanduser().read_text())
        for seg in data["segments"]:
            src = seg.get("source", data["source"])
            if src not in sources:
                sources.append(src)
            segments.append((sources.index(src), float(seg["start"]), float(seg["end"])))
    return sources, segments


def graph(segments, size, fps, gains, zoom, zoom_y, hold, master, video=True):
    w, h = size
    cw, ch = int(w / zoom) // 2 * 2, int(h / zoom) // 2 * 2
    cx, cy = (w - cw) // 2, int((h - ch) * zoom_y)
    parts, labels = [], []
    last = len(segments) - 1
    for i, (k, s, e) in enumerate(segments):
        if video:
            v = (f"[{k}:v]trim=start={s}:end={e},setpts=PTS-STARTPTS,"
                 f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
                 f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps={fps}")
            if zoom > 1 and i % 2:
                v += f",crop={cw}:{ch}:{cx}:{cy},scale={w}:{h}:flags=lanczos"
            if i == last and hold > 0:
                v += f",tpad=stop_mode=clone:stop_duration={hold}"
            parts.append(v + f",setsar=1,format=yuv420p[v{i}]")
        d = e - s
        out_fade = END_FADE if i == last else FADE
        a = (f"[{k}:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS,"
             f"aresample=48000,aformat=channel_layouts=stereo,volume={gains[k]:.2f}dB,"
             f"afade=t=in:d={FADE},afade=t=out:st={d - out_fade:.3f}:d={out_fade}")
        if i == last and hold > 0:
            a += f",apad=pad_dur={hold}"
        parts.append(a + f"[a{i}]")
        labels.append(f"[v{i}][a{i}]" if video else f"[a{i}]")
    vout = "[vc]" if video else ""
    parts.append(f"{''.join(labels)}concat=n={len(segments)}:v={int(video)}:a=1{vout}[ac]")
    parts.append(f"[ac]highpass=f=70,{master}[aout]")
    return ";".join(parts)


def inputs(sources):
    args = []
    for src in sources:
        args += ["-i", src]
    return args


def loudness(sources, segments, gains=None):
    """Integrated loudness (LUFS) of a list of segments, played in order."""
    used = sorted({k for k, _, _ in segments})
    remap = {k: i for i, k in enumerate(used)}
    segs = [(remap[k], s, e) for k, s, e in segments]
    g = {remap[k]: (gains or {}).get(k, 0.0) for k in used}
    graph_ = graph(segs, (0, 0), "", g, 1, 0, 0, "ebur128", video=False)
    err = run(["ffmpeg", "-hide_banner", "-nostats", *inputs([sources[k] for k in used]),
               "-filter_complex", graph_, "-map", "[aout]", "-f", "null", "-"]).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", err)[-1])


def match_gains(sources, segments, target):
    """Gain (dB) per source: the first is set to the target, and every other
    source to the level of what plays just before its first segment."""
    gains = {}
    for i, (k, _, _) in enumerate(segments):
        if k in gains:
            continue
        own = loudness(sources, [seg for seg in segments if seg[0] == k])
        if not gains:
            gains[k] = target - own
            continue
        before, span = [], 0.0  # the last MATCH_SPAN seconds before this source starts
        for j, s, e in reversed(segments[:i]):
            take = min(e - s, MATCH_SPAN - span)
            before.insert(0, (j, e - take, e))
            span += take
            if span >= MATCH_SPAN:
                break
        gains[k] = loudness(sources, before, gains) - own
    return gains


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("edit_lists", nargs="+", help="edit.json files, in play order")
    ap.add_argument("-o", "--output", required=True, type=Path)
    ap.add_argument("--zoom", type=float, default=1.1,
                    help="punch-in on every other segment; 1 turns it off")
    ap.add_argument("--zoom-y", type=float, default=0.5,
                    help="where the punch-in sits vertically: 0 top, 1 bottom")
    ap.add_argument("--hold-end", type=float, default=0.0,
                    help="seconds to hold the last frame at the end")
    ap.add_argument("--lufs", type=float, default=-14, help="target loudness")
    ap.add_argument("--crf", type=int, default=18, help="x264 quality (lower is better)")
    args = ap.parse_args()

    sources, segments = load(args.edit_lists)
    if not segments:
        sys.exit("error: no segments to render")
    w, h, fps = probe_video(sources[0])

    gains = match_gains(sources, segments, args.lufs)
    for k, src in enumerate(sources):
        print(f"{Path(src).name}: gain {gains[k]:+.1f} dB")
    # One fixed correction for the whole mix, then a peak limiter.
    mix = loudness(sources, segments, gains)
    limit = 10 ** (PEAK_DB / 20)
    master = (f"volume={args.lufs - mix:.2f}dB,"
              f"alimiter=limit={limit:.4f}:level=false:attack=5:release=50,aresample=48000")

    g = graph(segments, (w, h), fps, gains, args.zoom, args.zoom_y, args.hold_end, master)
    total = sum(e - s for _, s, e in segments) + args.hold_end
    print(f"rendering {len(segments)} segments ({total:.1f} s) to {args.output}")
    run(["ffmpeg", "-hide_banner", "-y", *inputs(sources), "-filter_complex", g,
         "-map", "[vc]", "-map", "[aout]",
         "-c:v", "libx264", "-preset", "slow", "-crf", str(args.crf), "-pix_fmt", "yuv420p",
         "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
         "-color_range", "tv", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
         "-map_metadata", "-1", str(args.output.expanduser())])
    print("done")


if __name__ == "__main__":
    main()
