"""Compare speech engines on real Italian voices with a reference text.

    python tests/bench/bench_speech.py [--clips 60] [--only NAME,...]

Voices: Google FLEURS, Italian test split (CC BY 4.0), downloaded at run time and never stored here.
Three recordings are built from the same sentences: clean, noisy, and a distant voice (quiet, noisy, echoing).
"Slides" are simulated: names and long words of the sentences, plus an equal number of words nobody says.
Prints word error rate, how many of the slide terms were heard, invented slide terms, and speed.
"""
import argparse
import csv
import io
import json
import platform
import random
import re
import subprocess
import sys
import tarfile
import time
import unicodedata
import urllib.request
import wave
from pathlib import Path

import numpy as np

FLEURS = "https://huggingface.co/datasets/google/fleurs/resolve/main/data/it_it/"
RATE = 16000


def words(t):
    t = unicodedata.normalize("NFC", t.lower())
    return re.findall(r"\w+", t)


def errors(ref, hyp):
    d = np.arange(len(hyp) + 1)
    for i, r in enumerate(ref, 1):
        prev, d[0] = d[0], i
        for j, h in enumerate(hyp, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (r != h))
    return int(d[-1])


def fetch(folder, n):
    folder.mkdir(parents=True, exist_ok=True)
    for f in ("test.tsv", "audio/test.tar.gz"):
        dest = folder / Path(f).name
        if not dest.exists():
            urllib.request.urlretrieve(FLEURS + f, dest)
    rows, seen = {}, set()
    for r in csv.reader(open(folder / "test.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
        if r[0] not in seen:
            seen.add(r[0])
            rows[r[1]] = r[2]
    keep, out = set(sorted(rows)[:: max(1, len(rows) // n)][:n]), []
    with tarfile.open(folder / "test.tar.gz") as t:
        for m in t:
            name = Path(m.name).name
            if name in keep:
                raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"],
                                     input=t.extractfile(m).read(), capture_output=True, check=True).stdout
                out.append((name, rows[name], np.frombuffer(raw, np.int16).astype(np.float32) / 32768))
    return sorted(out)


def build(clips):
    rng, gap, parts = np.random.default_rng(1), np.zeros(int(RATE * 1.2), np.float32), []
    for _, _, a in clips:
        parts += [a * (0.1 / (np.sqrt(np.mean(a ** 2)) + 1e-6)), gap]
    clean = np.concatenate(parts)
    pink = np.cumsum(rng.standard_normal(len(clean))).astype(np.float32)
    pink = np.diff(pink - np.convolve(pink, np.ones(400) / 400, "same"), prepend=0) + 0.02 * (pink - np.convolve(pink, np.ones(400) / 400, "same"))
    pink = (pink / pink.std()).astype(np.float32)
    tail = rng.standard_normal(int(RATE * 0.6)) * np.exp(-np.arange(int(RATE * 0.6)) / (RATE * 0.12))
    tail[0] = 6
    n = len(clean) + len(tail)
    echo = np.fft.irfft(np.fft.rfft(clean, n) * np.fft.rfft(tail, n), n)[: len(clean)].astype(np.float32)
    echo *= 0.1 / (echo.std() + 1e-9)
    return {"clean": clean, "noisy": clean + pink * clean.std() * 10 ** (-5 / 20), "distant": (echo + pink * echo.std() * 10 ** (-3 / 20)) * 0.06}


def save(path, a):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())


def slide_terms(clips, others):
    def pick(rows):
        found = []
        for t in rows:
            toks = re.findall(r"\w+", t)
            found += [w for i, w in enumerate(toks) if len(w) > 3 and i and w[0].isupper()]
        return sorted(set(found))
    said = pick([c[1] for c in clips])
    never = [w for w in pick(others) if w.lower() not in {x for c in clips for x in words(c[1])}]
    random.Random(1).shuffle(never)
    return said, never[: len(said)]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--clips", type=int, default=60)
    p.add_argument("--only", default="")
    p.add_argument("--cache", default="/tmp/fleurs-it")
    a = p.parse_args()
    folder = Path(a.cache)
    clips = fetch(folder, a.clips)
    names = {c[0] for c in clips}
    others = [r[2] for r in csv.reader(open(folder / "test.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE) if r[1] not in names]
    said, never = slide_terms(clips, others)
    ref, audio = [w for c in clips for w in words(c[1])], build(clips)
    seconds = len(audio["clean"]) / RATE
    print(f"{platform.platform()} {platform.machine()} | {len(clips)} voices, {seconds / 60:.1f} min, {len(ref)} words, {len(said)} terms on slides", flush=True)
    hot = said + never
    random.Random(2).shuffle(hot)
    script = Path(__file__).resolve().parents[2] / "tools/pipelines/_run_whisperx.py"
    clean_f = "highpass=f=120,dynaudnorm=f=250:g=15:m=30"
    turbo = "large-v3-turbo"
    cases = {
        "fw-small": ("small", {}), "fw-turbo": (turbo, {}), "fw-turbo+slides": (turbo, {"vocabulary": hot}),
        "fw-turbo+filter": (turbo, {"audio_filter": clean_f}), "fw-turbo+filter-vad": (turbo, {"vad_audio_filter": clean_f}),
        "mlx-turbo": (turbo, {"engine": "mlx-whisper"}), "mlx-turbo+slides": (turbo, {"engine": "mlx-whisper", "vocabulary": hot}),
        "mlx-turbo+filter-vad": (turbo, {"engine": "mlx-whisper", "vad_audio_filter": clean_f}),
        "mlx-large": ("large-v3", {"engine": "mlx-whisper"}),
        "parakeet": ("parakeet-tdt-0.6b-v3", {"engine": "parakeet-mlx"}),
    }
    chosen = a.only.split(",") if a.only else list(cases)
    print(f"{'engine':22}{'audio':9}{'WER':>7}{'terms':>8}{'invented':>10}{'heard':>8}{'x real time':>13}")
    for name in chosen:
        model, opt = cases[name]
        for kind, x in audio.items():
            f = folder / f"{kind}.wav"
            save(f, x)
            t0 = time.time()
            r = subprocess.run([sys.executable, str(script), str(f), model, "it", json.dumps(opt)], capture_output=True, text=True)
            took = time.time() - t0
            if r.returncode:
                print(f"{name:22}{kind:9} FAILED {r.stderr[-600:]}", flush=True)
                break
            d = json.loads(r.stdout.strip().splitlines()[-1])
            hyp = words(" ".join(s["text"] for s in d["segments"]))
            got = set(hyp)
            print(f"{name:22}{kind:9}{errors(ref, hyp) / len(ref):7.1%}{sum(w.lower() in got for w in said) / len(said):8.0%}"
                  f"{sum(w.lower() in got for w in never):10d}{d['speech_seconds'] / d['seconds']:8.0%}{seconds / took:13.1f}", flush=True)


if __name__ == "__main__":
    main()
