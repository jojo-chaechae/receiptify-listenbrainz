#!/usr/bin/env python3
"""Render a ListenBrainz top-tracks receipt as a PNG, without the website.

    python3 receipt.py rob --range year -o rob-2026.png

Needs Pillow (pip install pillow). Uses the fonts and images in public/, so the
receipt matches the site's look.
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

API = "https://api.listenbrainz.org/1"
USER_AGENT = "receiptify-listenbrainz/1.0"
# Fonts and images: public/ in the repo, assets/ when bundled elsewhere.
_HERE = Path(__file__).resolve().parent
ASSETS = next((d for d in (_HERE / "public", _HERE / "assets")
               if (d / "Merchant_Copy.ttf").exists()), _HERE / "public")

# Same ranges, order numbers and labels as public/listenbrainz.js.
RANGES = {
    "this_week": (1, "THIS WEEK"),
    "week": (2, "LAST WEEK"),
    "this_month": (3, "THIS MONTH"),
    "month": (4, "LAST MONTH"),
    "quarter": (5, "LAST QUARTER"),
    "half_yearly": (6, "LAST 6 MONTHS"),
    "this_year": (7, "THIS YEAR"),
    "year": (8, "LAST YEAR"),
    "all_time": (9, "ALL TIME"),
}

# Layout in CSS pixels, taken from public/styles.css, drawn at SCALE x.
SCALE = 2
WIDTH = 340
PAD = 20
CELL_PAD = 10
NAME_WIDTH = 225
MONO_SIZE = 23  # 2rem at a 10px root, with the font's 115% size-adjust
MONO_LINE = 23
LOGO_SIZE = 33
PERIOD_SIZE = 15
SANS_BOLD = ["HelveticaNeue-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf",
             "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf"]
SANS = ["HelveticaNeue.ttf", "Arial.ttf", "arial.ttf",
        "LiberationSans-Regular.ttf", "DejaVuSans.ttf"]


class ReceiptError(Exception):
    pass


def get_json(path):
    req = urllib.request.Request(API + path, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            if res.status == 204:
                return None
            return json.load(res)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return 404
        raise ReceiptError(f"ListenBrainz returned HTTP {e.code} for {path}")
    except urllib.error.URLError as e:
        raise ReceiptError(f"Could not reach ListenBrainz: {e.reason}")


def fetch_tracks(user, range_, count):
    quoted = urllib.parse.quote(user, safe="")
    if get_json(f"/user/{quoted}/listen-count") == 404:
        raise ReceiptError(f"ListenBrainz user '{user}' does not exist")

    stats = get_json(f"/stats/user/{quoted}/recordings?range={range_}&count={count}")
    if stats == 404:
        raise ReceiptError(f"ListenBrainz user '{user}' does not exist")
    recordings = ((stats or {}).get("payload") or {}).get("recordings") or []
    if not recordings:
        raise ReceiptError(
            f"ListenBrainz has no stats for '{range_}' yet. "
            "Stats are updated daily; try another range."
        )

    mbids = [r["recording_mbid"] for r in recordings if r.get("recording_mbid")]
    lengths = {}
    if mbids:
        try:
            meta = get_json("/metadata/recording/?recording_mbids=" + ",".join(mbids))
        except ReceiptError:
            meta = None  # lengths are optional
        for mbid, info in (meta if isinstance(meta, dict) else {}).items():
            ms = ((info or {}).get("recording") or {}).get("length")
            if ms:
                lengths[mbid] = round(ms / 1000)

    return [
        {
            "plays": r.get("listen_count") or 0,
            "name": (r.get("track_name") or "").upper(),
            "artist": (r.get("artist_name") or "").upper(),
            "length": lengths.get(r.get("recording_mbid")),
        }
        for r in recordings
    ]


def fmt_length(seconds):
    return f"{seconds // 60}:{seconds % 60:02d}"


def fmt_total(seconds):
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    head = f"{days}:{hours:02d}" if days else f"{hours}"
    return f"{head}:{minutes:02d}:{secs:02d}"


def load_font(candidates, size):
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def wrap(text, font, width):
    """Split text into lines no wider than width, breaking long words too."""
    lines, line = [], ""
    for word in text.split():
        candidate = f"{line} {word}" if line else word
        if font.getlength(candidate) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
        while font.getlength(word) > width:
            cut = len(word)
            while cut > 1 and font.getlength(word[:cut]) > width:
                cut -= 1
            lines.append(word[:cut])
            word = word[cut:]
        line = word
    if line:
        lines.append(line)
    return lines or [""]


def render(user, range_, tracks, today=None):
    s = SCALE
    num, label = RANGES[range_]
    today = today or date.today()
    mono = ImageFont.truetype(str(ASSETS / "Merchant_Copy.ttf"), MONO_SIZE * s)
    logo = load_font(SANS_BOLD, LOGO_SIZE * s)
    period = load_font(SANS, PERIOD_SIZE * s)
    line_h = MONO_LINE * s
    left, right = PAD * s, (PAD + WIDTH) * s
    name_x = left + mono.getbbox("999")[2] + 2 * CELL_PAD * s
    name_w = NAME_WIDTH * s
    ops = []  # deferred draw calls, so the canvas height is known first
    y = PAD * s

    def text(x, y, value, font, anchor="la"):
        ops.append(("text", (x, y), value, font, anchor))

    def dashed(y):
        ops.append(("dash", y))

    def mono_line(value, align="left"):
        nonlocal y
        if align == "center":
            text((left + right) // 2, y, value, mono, "ma")
        else:
            text(left, y, value, mono)
        y += line_h

    y += 15 * s
    text((left + right) // 2, y, "RECEIPTIFY", logo, "ma")
    y += round(LOGO_SIZE * 1.1 * s) + 10 * s
    text((left + right) // 2, y, label, period, "ma")
    y += round(PERIOD_SIZE * 1.4 * s) + 15 * s

    mono_line(f"ORDER #000{num} FOR {user.upper()}")
    mono_line(f"{today:%A, %B} {today.day}, {today.year}".upper())
    y += 15 * s

    dashed(y)
    y += 2 * s
    text(left, y, "QTY", mono)
    text(name_x, y, "ITEM", mono)
    text(right, y, "AMT", mono, "ra")
    y += line_h + 2 * s
    dashed(y)
    y += 2 * s

    total_plays = total_time = 0
    for t in tracks:
        total_plays += t["plays"]
        if t["length"]:
            total_time += t["plays"] * t["length"]
        rows = wrap(f'{t["name"]} - {t["artist"]}', mono, name_w)
        text(left, y, str(t["plays"]), mono)
        text(right, y, fmt_length(t["length"]) if t["length"] else "-:--", mono, "ra")
        for i, row in enumerate(rows):
            text(name_x, y + i * line_h, row, mono)
        y += len(rows) * line_h + 4 * s

    dashed(y)
    y += 2 * s
    text(left, y, "ITEM COUNT:", mono)
    text(right, y, str(total_plays), mono, "ra")
    y += line_h + 4 * s
    text(left, y, "TOTAL:", mono)
    text(right, y, fmt_total(total_time), mono, "ra")
    y += line_h + 2 * s
    dashed(y)
    y += 15 * s

    mono_line("CARD #: **** **** **** 2023")
    mono_line("AUTH CODE: 123421")
    mono_line(f"CARDHOLDER: {user.upper()}")
    y += 15 * s

    mono_line("THANK YOU FOR VISITING!", "center")
    y += 10 * s
    barcode = Image.open(ASSETS / "barcode.png").convert("RGBA")
    bw = round(WIDTH * 0.7 * s)
    barcode = barcode.resize((bw, round(barcode.height * bw / barcode.width)), Image.LANCZOS)
    barcode_pos = ((left + right - bw) // 2, y)
    y += barcode.height + 10 * s
    mono_line("github.com/jojo-chaechae/", "center")
    mono_line("receiptify-listenbrainz", "center")
    y += (15 + PAD) * s

    size = ((WIDTH + 2 * PAD) * s, y)
    paper = Image.open(ASSETS / "wrinkled-paper-texture-7.jpg").convert("RGB")
    scale = max(size[0] / paper.width, size[1] / paper.height, 1)
    if scale > 1:
        paper = paper.resize((round(paper.width * scale), round(paper.height * scale)))
    cx, cy = (paper.width - size[0]) // 2, (paper.height - size[1]) // 2
    img = paper.crop((cx, cy, cx + size[0], cy + size[1]))
    img = ImageEnhance.Brightness(img).enhance(1.05).convert("RGBA")
    img.alpha_composite(barcode, barcode_pos)

    draw = ImageDraw.Draw(img)
    ink = (34, 34, 34)
    for op in ops:
        if op[0] == "text":
            _, xy, value, font, anchor = op
            draw.text(xy, value, font=font, fill=ink, anchor=anchor)
        else:
            for x in range(left, right, 6 * s):
                draw.line([(x, op[1]), (min(x + 3 * s, right), op[1])], fill=ink, width=s)
    return img.convert("RGB")


def main():
    p = argparse.ArgumentParser(description="Render a ListenBrainz top-tracks receipt as a PNG.")
    p.add_argument("username", help="ListenBrainz username")
    p.add_argument("-r", "--range", default="month", choices=RANGES,
                   help="time range (default: month, i.e. last month)")
    p.add_argument("-o", "--output", help="output file (default: receiptify-<user>-<range>.png)")
    p.add_argument("-n", "--count", type=int, default=10, help="number of tracks (default: 10)")
    args = p.parse_args()

    try:
        tracks = fetch_tracks(args.username, args.range, args.count)
    except ReceiptError as e:
        sys.exit(f"error: {e}")
    out = Path(args.output or f"receiptify-{args.username}-{args.range}.png")
    render(args.username, args.range, tracks).save(out)
    print(out)


if __name__ == "__main__":
    main()
