"""Compare slide readers on simulated Italian slides, compressed like a video.

    python tests/bench_ocr.py [--slides 24]

Text: Google FLEURS, Italian test sentences (CC BY 4.0), downloaded at run time and never stored here.
Three styles: sharp, small and heavily compressed, and a slide filmed in a room (tilted, dim, blurred).
Prints character error rate, accented letters kept, and seconds per frame.
"""
import argparse
import csv
import glob
import io
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).parent / "bench"))
from bench_speech import FLEURS, errors

FONTS = ["/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf",
         "/System/Library/Fonts/Supplemental/Georgia.ttf"] + glob.glob("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
FONTS = [f for f in FONTS if Path(f).exists()]


def wrap(text, width):
    lines, line = [], ""
    for w in text.split():
        if len(line) + len(w) + 1 > width and line:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return lines + [line]


def slide(rows, i, style):
    size, chars = (54, 58) if style != "small" else (30, 100)
    dark = i % 3 == 0
    img = Image.new("RGB", (1920, 1080), (24, 34, 60) if dark else (250, 250, 246))
    font, y, d = ImageFont.truetype(FONTS[i % len(FONTS)], size), 90, ImageDraw.Draw(img)
    for t in rows:
        for line in wrap(t, chars):
            d.text((110, y), line, font=font, fill=(240, 240, 240) if dark else (30, 30, 30))
            y += int(size * 1.35)
        y += size // 2
    quality = 60
    if style == "small":
        img, quality = img.resize((1280, 720), Image.LANCZOS), 30
    if style == "filmed":
        img = img.rotate(2.5, expand=True, fillcolor=(70, 60, 50), resample=Image.BICUBIC).resize((1500, 880))
        room = Image.new("RGB", (1920, 1080), (60, 52, 45))
        room.paste(img, (240, 90))
        img, quality = ImageEnhance.Contrast(room.filter(ImageFilter.GaussianBlur(1.4))).enhance(0.6), 40
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return Image.open(buf).convert("RGB")


def tesseract(path):
    return subprocess.run(["tesseract", path, "-", "-l", "ita"], capture_output=True, text=True, check=True).stdout


def apple(path):
    from ocrmac import ocrmac
    return "\n".join(t for t, _, _ in ocrmac.OCR(path, language_preference=["it-IT"]).recognize())


def rapid(path, _engine=[]):
    if not _engine:
        from rapidocr import RapidOCR
        _engine.append(RapidOCR())
    return "\n".join(_engine[0](path).txts or [])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--slides", type=int, default=24)
    n = p.parse_args().slides
    raw = urllib.request.urlopen(FLEURS + "test.tsv").read().decode("utf-8")
    texts = sorted({r[2] for r in csv.reader(io.StringIO(raw), delimiter="\t", quoting=csv.QUOTE_NONE)})
    print(f"{'reader':12}{'slide':9}{'CER':>7}{'accents':>9}{'s/frame':>9}")
    with tempfile.TemporaryDirectory() as tmp:
        for name, read in (("tesseract", tesseract), ("apple", apple), ("rapidocr", rapid)):
            for style in ("sharp", "small", "filmed"):
                wrong = total = kept = accents = 0
                took = 0.0
                try:
                    for i in range(n):
                        rows = texts[i * 3: i * 3 + (3 if style == "small" else 2)]  # more would not fit
                        f = f"{tmp}/{style}{i}.png"
                        if not Path(f).exists():
                            slide(rows, i, style).save(f)
                        t0 = time.time()
                        got = read(f)
                        took += time.time() - t0
                        ref, hyp = (re.sub(r"\s+", " ", x).strip() for x in (" ".join(rows), got))
                        wrong, total = wrong + errors(ref, hyp), total + len(ref)
                        for c in "àèéìòù":
                            accents += ref.count(c)
                            kept += min(ref.count(c), hyp.count(c))
                    print(f"{name:12}{style:9}{wrong / total:7.1%}{kept / max(1, accents):9.0%}{took / n:9.2f}", flush=True)
                except Exception as e:
                    print(f"{name:12}{style:9} FAILED {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
