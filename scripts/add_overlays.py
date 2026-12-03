#!/usr/bin/env python3
"""Add on-screen text and image cutaways to a rendered video.

Reads a JSON list of overlay items and burns them into the video:

  text     a card with one or more lines, shown from `start` to `end`
  stack    lines that appear one at a time (each with its own `at` time)
           and stay until `end`: key words in sync with speech, or a series
           of numbers that builds up
  cutaway  a still image (screenshot, chart) shown full screen over a blurred
           copy of the video while the audio keeps playing; instead of an
           image, `"calendar": "YYYY-MM-DD"` draws that month with the day marked
  captions subtitles: a list of `phrases` ({"text", "start", "end"}), or a
           `file` with them, as make_captions.py writes; one phrase at a time

Every item takes `start`/`end` in seconds on the video's own timeline (a stack
takes `end` and an `at` per line), a `style` (card, highlight, hook, big,
footer, caption), a `zone` (top, center, bottom, footer, captions) and
optionally `scale` (size factor) and `max_width` (px at 1080 wide). In text,
*asterisks* mark words to colour with the `accent` colour, set per item or per
stack line. Emoji use the colour emoji font. Example item:

  {"type": "text", "style": "card", "zone": "top", "start": 12.4, "end": 16.2,
   "text": "*IPO* = first sale of shares to the public", "accent": "#2563EB"}

Next to `items`, an optional `styles` object changes the look per video, e.g.
`"styles": {"highlight": {"bg": "#111827F2", "color": "#FFFFFF"}}`; colours
are hex (#RRGGBB or #RRGGBBAA) and `null` removes a setting (`"bg": null`
drops the card behind the text).

Usage:
  add_overlays.py <video> <overlays.json> [-o <output.mp4>] [--preview <dir>]

`--preview` saves a still of each overlay, to check the layout before the
full render; without -o it renders only the stills.

Requires ffmpeg and Pillow. Fonts default to the macOS system fonts; pass
--font and --emoji-font on other systems.
"""

import argparse
import calendar
import datetime
import json
import re
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = "/System/Library/Fonts/SFNS.ttf"
EMOJI_FONT = "/System/Library/Fonts/Apple Color Emoji.ttc"
EMOJI_PX = 160  # the colour emoji font only has fixed bitmap sizes
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿]"
                      "(?:️|‍[\U0001F000-\U0001FAFF☀-➿])*️?")

# Sizes are for a 1080-px-wide frame and scale with the video.
STYLES = {
    "card":      dict(size=60, weight="Bold", color="#111111", bg=(255, 255, 255, 242),
                      radius=26, pad=(34, 20), accent="#2563EB"),
    "highlight": dict(size=64, weight="Heavy", color="#FFFFFF", bg=(17, 24, 39, 240),
                      radius=26, pad=(36, 22), accent="#60A5FA"),
    "hook":      dict(size=118, weight="Black", color="#60A5FA", stroke=10,
                      accent="#FFFFFF"),
    "big":       dict(size=100, weight="Black", color="#FFFFFF", stroke=9,
                      accent="#60A5FA"),
    "footer":    dict(size=36, weight="Semibold", color="#FFFFFF", bg=(0, 0, 0, 150),
                      radius=20, pad=(24, 12), accent="#60A5FA"),
    "caption":   dict(size=66, weight="Heavy", color="#FFFFFF", stroke=7,
                      accent="#FFFFFF"),
}
# Vertical placement as a fraction of the frame height; kept clear of the
# app UI that short-video players draw at the top and bottom.
ZONES = {"top": 0.125, "center": 0.5, "bottom": 0.80, "footer": 0.835, "captions": 0.765}
CUTAWAY_CENTER = 0.515  # cutaways sit between the top text and the captions
CUTAWAY_MAX_H = 0.40
MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July",
                 "August", "September", "October", "November", "December"],
          "pt": ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho",
                 "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]}
WEEKDAYS = {"en": "SMTWTFS", "pt": "DSTQQSS"}  # weeks start on Sunday


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def probe(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=width,height,r_frame_rate", "-of", "json", str(path)]).stdout
    s = json.loads(out)["streams"][0]
    return s["width"], s["height"], s["r_frame_rate"]


# --- drawing -------------------------------------------------------------

class Painter:
    def __init__(self, width, font_path, emoji_path, styles=None):
        self.k = width / 1080
        self.font_path, self.emoji_path = font_path, emoji_path
        self.styles = {name: dict(st) for name, st in STYLES.items()}
        for name, changes in (styles or {}).items():
            st = self.styles.setdefault(name, {})
            for key, value in changes.items():
                if value is None:
                    st.pop(key, None)
                else:
                    st[key] = tuple(value) if isinstance(value, list) else value

    @lru_cache(maxsize=None)
    def font(self, size, weight):
        f = ImageFont.truetype(self.font_path, size)
        try:
            f.set_variation_by_name(weight)
        except (OSError, ValueError):
            pass  # not a variable font: use it as it is
        return f

    @lru_cache(maxsize=None)
    def emoji(self, cluster, size):
        f = ImageFont.truetype(self.emoji_path, EMOJI_PX)
        img = Image.new("RGBA", (EMOJI_PX * 2, EMOJI_PX * 2), (0, 0, 0, 0))
        ImageDraw.Draw(img).text((0, 0), cluster, font=f, embedded_color=True)
        img = img.crop(img.getbbox() or (0, 0, 1, 1))
        return img.resize((max(1, round(img.width * size / img.height)), size), Image.LANCZOS)

    def runs(self, text):
        """[(text, kind)] with kind text/accent/emoji; *...* marks accent."""
        out = []
        for i, part in enumerate(text.split("*")):
            kind, pos = ("accent" if i % 2 else "text"), 0
            for m in EMOJI_RE.finditer(part):
                if m.start() > pos:
                    out.append((part[pos:m.start()], kind))
                out.append((m.group(), "emoji"))
                pos = m.end()
            if pos < len(part):
                out.append((part[pos:], kind))
        return out

    def words(self, text):
        """Split runs into words (lists of runs) at spaces."""
        words, cur = [], []
        for chunk, kind in self.runs(text):
            if kind == "emoji":
                cur.append((chunk, kind))
                continue
            pieces = chunk.split(" ")
            for j, p in enumerate(pieces):
                if j and cur:
                    words.append(cur)
                    cur = []
                if p:
                    cur.append((p, kind))
        if cur:
            words.append(cur)
        return words

    def measure(self, word, font, size):
        w = 0
        for chunk, kind in word:
            w += self.emoji(chunk, round(size * 1.0)).width + size * 0.08 \
                if kind == "emoji" else font.getlength(chunk)
        return w

    def layout(self, text, font, size, max_w):
        """Wrap text into lines that fit max_w; explicit newlines are kept."""
        lines = []
        for para in text.split("\n"):
            cur, cur_w = [], 0.0
            space = font.getlength(" ")
            for word in self.words(para):
                w = self.measure(word, font, size)
                if cur and cur_w + space + w > max_w:
                    lines.append((cur, cur_w))
                    cur, cur_w = [], 0.0
                cur_w += (space if cur else 0) + w
                cur.append(word)
            lines.append((cur, cur_w))
        return lines

    def text_block(self, text, style, accent=None, max_width=940, scale=1.0):
        """Render text in a style to an RGBA image (card, shadow and all)."""
        st = self.styles[style]
        k = self.k * scale
        size = round(st["size"] * k)
        font = self.font(size, st["weight"])
        stroke = round(st.get("stroke", 0) * k)
        padx, pady = (round(p * k) for p in st.get("pad", (0, 0)))
        lines = self.layout(text, font, size, max_width * k - 2 * padx)
        ascent, descent = font.getmetrics()
        line_h = round(size * 1.18)
        content_w = round(max(w for _, w in lines)) + 2 * stroke
        content_h = line_h * (len(lines) - 1) + ascent + descent + 2 * stroke
        shadow = round(18 * k)
        box_w, box_h = content_w + 2 * padx, content_h + 2 * pady
        img = Image.new("RGBA", (box_w + 2 * shadow, box_h + 2 * shadow), (0, 0, 0, 0))
        if "bg" in st:
            sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(sh).rounded_rectangle(
                (shadow, shadow + round(6 * k), shadow + box_w, shadow + box_h + round(6 * k)),
                radius=round(st["radius"] * k), fill=(0, 0, 0, 90))
            img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(shadow / 2)))
            ImageDraw.Draw(img).rounded_rectangle(
                (shadow, shadow, shadow + box_w, shadow + box_h),
                radius=round(st["radius"] * k), fill=st["bg"])
        draw = ImageDraw.Draw(img)
        colors = {"text": st["color"], "accent": accent or st["accent"]}
        for i, (line, w) in enumerate(lines):
            x = shadow + padx + stroke + (content_w - 2 * stroke - w) / 2
            base = shadow + pady + stroke + ascent + i * line_h
            for j, word in enumerate(line):
                if j:
                    x += font.getlength(" ")
                for chunk, kind in word:
                    if kind == "emoji":
                        em = self.emoji(chunk, round(size * 1.0))
                        img.alpha_composite(em, (round(x + size * 0.04),
                                                 round(base + descent * 0.55 - em.height)))
                        x += em.width + size * 0.08
                    else:
                        draw.text((x, base), chunk, font=font, fill=colors[kind], anchor="ls",
                                  stroke_width=stroke, stroke_fill="#000000")
                        x += font.getlength(chunk)
        return img

    def framed(self, img, max_w, max_h):
        """A still with rounded corners and a soft shadow, scaled to fit."""
        k = self.k
        scale = min(max_w / img.width, max_h / img.height)
        img = img.convert("RGBA").resize((round(img.width * scale), round(img.height * scale)),
                                         Image.LANCZOS)
        radius, shadow = round(24 * k), round(30 * k)
        mask = Image.new("L", img.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, *img.size), radius=radius, fill=255)
        out = Image.new("RGBA", (img.width + 2 * shadow, img.height + 2 * shadow), (0, 0, 0, 0))
        sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle(
            (shadow, shadow + round(10 * k), shadow + img.width, shadow + img.height + round(10 * k)),
            radius=radius, fill=(0, 0, 0, 160))
        out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(shadow / 2)))
        out.paste(img, (shadow, shadow), mask)
        return out

    def calendar(self, day, lang="en", accent="#E5484D"):
        """A month calendar card with `day` circled."""
        k = self.k
        cols, cell = 7, round(108 * k)
        pad, head = round(40 * k), round(130 * k)
        weeks = calendar.Calendar(firstweekday=6).monthdayscalendar(day.year, day.month)
        w = pad * 2 + cols * cell
        h = head + round(80 * k) + len(weeks) * cell + pad
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, w, h), radius=round(30 * k), fill="#FFFFFF")
        d.rounded_rectangle((0, 0, w, head), radius=round(30 * k), fill=accent)
        d.rectangle((0, head - round(30 * k), w, head), fill=accent)
        title = f"{MONTHS[lang][day.month - 1].upper()} {day.year}"
        d.text((w / 2, head / 2), title, font=self.font(round(64 * k), "Heavy"),
               fill="#FFFFFF", anchor="mm")
        small = self.font(round(38 * k), "Bold")
        for c, ch in enumerate(WEEKDAYS[lang]):
            d.text((pad + c * cell + cell / 2, head + round(46 * k)), ch, font=small,
                   fill="#8A8A8E", anchor="mm")
        num = self.font(round(46 * k), "Semibold")
        top = head + round(80 * k)
        for r, week in enumerate(weeks):
            for c, n in enumerate(week):
                if not n:
                    continue
                cx, cy = pad + c * cell + cell / 2, top + r * cell + cell / 2
                if n == day.day:
                    rr = cell * 0.44
                    d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=accent)
                    d.text((cx, cy), str(n), font=self.font(round(50 * k), "Heavy"),
                           fill="#FFFFFF", anchor="mm")
                else:
                    d.text((cx, cy), str(n), font=num, fill="#1C1C1E", anchor="mm")
        return img


# --- timeline ------------------------------------------------------------

def plan(items, painter, W, H, workdir):
    """Turn overlay items into placed images: (png, x, y, start, end, animated),
    cutaway windows and caption tracks."""
    placed, windows, tracks = [], [], []
    for n, it in enumerate(items):
        kind = it["type"]
        if kind == "captions":
            tracks.append(caption_track(it, painter, W, H, workdir, n))
            continue
        if kind == "cutaway":
            if "calendar" in it:
                img = painter.calendar(datetime.date.fromisoformat(it["calendar"]),
                                       it.get("lang", "en"), it.get("accent", "#E5484D"))
                img = painter.framed(img, 0.8 * W, (CUTAWAY_MAX_H - 0.02) * H)
            else:
                img = painter.framed(Image.open(Path(it["image"]).expanduser()),
                                     0.9 * W, CUTAWAY_MAX_H * H)
            x, y = (W - img.width) // 2, round(CUTAWAY_CENTER * H - img.height / 2)
            windows.append((it["start"], it["end"]))
            placed.append(save(img, workdir, n, 0, x, y, it["start"], it["end"], False))
            continue
        zone, style = it.get("zone", "top"), it.get("style", "card")
        lines = it["lines"] if kind == "stack" else [{"text": it["text"], "at": it["start"]}]
        imgs = [painter.text_block(ln["text"], style, ln.get("accent", it.get("accent")),
                                   it.get("max_width", 940) / it.get("scale", 1.0),
                                   it.get("scale", 1.0)) for ln in lines]
        gap = round(-10 * painter.k)  # cards carry their own shadow margin
        total = sum(i.height for i in imgs) + gap * (len(imgs) - 1)
        y = {"top": ZONES["top"] * H, "center": ZONES["center"] * H - total / 2}.get(
            zone, ZONES.get(zone, 0.8) * H - total)
        for j, (img, ln) in enumerate(zip(imgs, lines)):
            x = (W - img.width) // 2
            placed.append(save(img, workdir, n, j, x, round(y), ln["at"], it["end"], True))
            y += img.height + gap
    placed.sort(key=lambda p: not p[-1])  # cutaway stills go under the text
    return placed, windows, tracks


def caption_track(it, painter, W, H, workdir, n):
    """Captions as one image sequence: a full-width strip per phrase, with
    blank strips in the gaps, timed by an ffconcat list. One video input for
    all phrases keeps the filter graph small."""
    phrases = it.get("phrases")
    if phrases is None:
        phrases = json.loads(Path(it["file"]).expanduser().read_text())["phrases"]
    phrases = sorted((p for p in phrases if p["text"].strip()), key=lambda p: p["start"])
    scale = it.get("scale", 1.0)
    imgs = [painter.text_block(p["text"], it.get("style", "caption"), it.get("accent"),
                               it.get("max_width", 980) / scale, scale) for p in phrases]
    strip_h = max((i.height for i in imgs), default=1)
    folder = workdir / f"captions{n:03d}"
    folder.mkdir()
    Image.new("RGBA", (W, strip_h), (0, 0, 0, 0)).save(folder / "blank.png")
    entries, t = [], 0.0
    min_gap = 0.07  # shorter gaps would flash a blank frame: keep the caption up
    for j, (p, img) in enumerate(zip(phrases, imgs)):
        start = max(float(p["start"]), t)
        nxt = float(phrases[j + 1]["start"]) if j + 1 < len(phrases) else None
        end = float(p["end"]) if nxt is None else min(float(p["end"]), nxt)
        if nxt is not None and nxt - end < min_gap:
            end = nxt
        if end - start < 0.01:
            continue
        if start - t > 0.001:
            entries.append(("blank.png", start - t))
        strip = Image.new("RGBA", (W, strip_h), (0, 0, 0, 0))
        strip.alpha_composite(img, ((W - img.width) // 2, strip_h - img.height))
        name = f"p{j:04d}.png"
        strip.save(folder / name)
        entries.append((name, end - start))
        t = end
    entries += [("blank.png", 1.0), ("blank.png", None)]  # the last entry needs a twin
    lines = ["ffconcat version 1.0"]
    for name, dur in entries:
        lines.append(f"file '{name}'")
        if dur is not None:
            lines.append(f"duration {dur:.3f}")
    playlist = folder / "list.ffconcat"
    playlist.write_text("\n".join(lines) + "\n")
    y = round(ZONES[it.get("zone", "captions")] * H - strip_h)
    return playlist, y


def save(img, workdir, n, j, x, y, start, end, animated):
    path = workdir / f"item{n:03d}_{j}.png"
    img.save(path)
    return (path, x, y, float(start), float(end), animated)


def build_graph(placed, windows, tracks, W, H, fps, k):
    fin, fout, slide = 0.18, 0.15, round(24 * k)
    filters, cur = [], "0:v"
    if windows:
        enable = "+".join(f"between(t,{a},{b})" for a, b in windows)
        filters += [
            "[0:v]split[base][bsrc]",
            f"[bsrc]scale={W // 4}:{H // 4},gblur=sigma=6,scale={W}:{H},"
            "eq=brightness=-0.18:saturation=0.75[blur]",
            f"[base][blur]overlay=enable='{enable}'[bg]",
        ]
        cur = "bg"
    args = []
    for i, (path, x, y, start, end, animated) in enumerate(placed, start=1):
        dur = max(0.05, end - start)
        args += ["-loop", "1", "-framerate", fps, "-t", f"{dur:.3f}", "-i", str(path)]
        chain = f"[{i}:v]format=rgba"
        if animated:
            chain += (f",fade=t=in:st=0:d={fin}:alpha=1"
                      f",fade=t=out:st={max(0, dur - fout):.3f}:d={fout}:alpha=1")
        filters.append(chain + f",setpts=PTS-STARTPTS+{start}/TB[o{i}]")
        ypos = f"{y}+{slide}*max(0,1-(t-{start})/{fin})" if animated else str(y)
        filters.append(f"[{cur}][o{i}]overlay=x={x}:y='{ypos}':eof_action=pass"
                       f":enable='between(t,{start},{end})'[v{i}]")
        cur = f"v{i}"
    for i, (playlist, y) in enumerate(tracks, start=len(placed) + 1):  # captions on top
        args += ["-f", "concat", "-safe", "0", "-i", str(playlist)]
        filters.append(f"[{i}:v]format=rgba,fps={fps}[c{i}]")
        filters.append(f"[{cur}][c{i}]overlay=x=0:y={y}:eof_action=pass[v{i}]")
        cur = f"v{i}"
    return args, ";".join(filters), cur


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video", type=Path)
    ap.add_argument("overlays", type=Path, help="JSON with an `items` list")
    ap.add_argument("-o", "--output", type=Path, help="video to write")
    ap.add_argument("--preview", type=Path,
                    help="save a still of each overlay here (alone, or before the render)")
    ap.add_argument("--font", default=FONT)
    ap.add_argument("--emoji-font", default=EMOJI_FONT)
    ap.add_argument("--crf", type=int, default=17)
    args = ap.parse_args()
    if not args.output and not args.preview:
        ap.error("pass -o <output> and/or --preview <dir>")

    video = args.video.expanduser()
    spec = json.loads(args.overlays.expanduser().read_text())
    items = spec["items"]
    W, H, fps = probe(video)
    painter = Painter(W, args.font, args.emoji_font, spec.get("styles"))
    work = Path(tempfile.mkdtemp(prefix="overlays_"))
    try:
        placed, windows, tracks = plan(items, painter, W, H, work)
        inputs, graph, last = build_graph(placed, windows, tracks, W, H, fps, painter.k)
        if args.preview:
            still_previews(video, inputs, graph, last, placed, fps,
                           args.preview.expanduser(), work)
            print(f"previews: {args.preview}")
            if not args.output:
                return
        print(f"{len(items)} items, {len(placed)} layers, {len(windows)} cutaways, "
              f"{len(tracks)} caption tracks")
        print(f"rendering {args.output}")
        script = write_script(work, graph)
        run(["ffmpeg", "-hide_banner", "-y", "-i", str(video), *inputs,
             "-filter_complex_script", str(script), "-map", f"[{last}]", "-map", "0:a?",
             "-c:v", "libx264", "-preset", "slow", "-crf", str(args.crf), "-pix_fmt", "yuv420p",
             "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
             "-color_range", "tv", "-c:a", "copy", "-movflags", "+faststart",
             "-map_metadata", "-1", str(args.output.expanduser())])
        print("done")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def write_script(work, graph):
    path = work / "graph.txt"
    path.write_text(graph)
    return path


def still_previews(video, inputs, graph, last, placed, fps, folder, work):
    """One frame per layer, taken 0.4 s after it appears, from the full graph."""
    folder.mkdir(parents=True, exist_ok=True)
    num, den = (float(x) for x in fps.split("/"))
    frame = 0.9 * den / num  # a window shorter than one frame catches exactly one
    times = sorted({round(min(end - 0.05, start + 0.4), 2) for _, _, _, start, end, _ in placed})
    select = "+".join(f"between(t,{t:.2f},{t + frame:.4f})" for t in times)
    script = write_script(work, graph + f";[{last}]select='{select}',scale=540:-2[still]")
    run(["ffmpeg", "-v", "error", "-y", "-i", str(video), *inputs,
         "-filter_complex_script", str(script), "-map", "[still]", "-fps_mode", "vfr",
         str(folder / "still_%03d.jpg")])
    (folder / "times.txt").write_text("\n".join(f"still_{i + 1:03d}.jpg {t:.2f}"
                                                for i, t in enumerate(times)) + "\n")


if __name__ == "__main__":
    main()
