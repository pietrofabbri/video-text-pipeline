#!/usr/bin/env bash
# Prova completa su un Mac con chip Apple: due slide in italiano e una voce sintetica,
# lette da Apple Vision e da mlx-whisper con i modelli veri. Senza tesseract.
# La lancia GitHub Actions. Servono ffmpeg e, nel python in uso: pyyaml pillow ocrmac
# faster-whisper "av<18" mlx-whisper
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
mkdir "$work/video"
cp -R tools "$work/tools"
mkdir "$work/config"

say -v Alice -o "$work/a.aiff" "Buongiorno a tutti. Oggi parliamo di musica e di storia."
say -v Alice -o "$work/b.aiff" "Adesso passiamo alla matematica."
python3 - "$work" <<'PY'
import sys
from PIL import Image, ImageDraw, ImageFont
font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 60)
for name, text in (("a", "Perché la musica è cultura"), ("b", "Il costo è lineare")):
    img = Image.new("RGB", (1280, 720), "white")
    ImageDraw.Draw(img).text((80, 260), text, font=font, fill="black")
    img.save(f"{sys.argv[1]}/{name}.png")
PY
for x in a b; do
  ffmpeg -y -v error -loop 1 -framerate 10 -i "$work/$x.png" -i "$work/$x.aiff" -af apad -ar 44100 -ac 1 -t 14 \
    -pix_fmt yuv420p "$work/$x.mp4"
done
printf "file '%s'\nfile '%s'\n" "$work/a.mp4" "$work/b.mp4" > "$work/list.txt"
ffmpeg -y -v error -f concat -safe 0 -i "$work/list.txt" "$work/video/prova.mp4"

cat > "$work/config/pipelines.yaml" <<'YAML'
default:
  timeline: true
  pipelines: ["whisperx", "ocr"]
  whisperx: {model: "small", language: "it"}
  ocr: {frame_interval_seconds: 2, language: "ita"}
YAML
cat > "$work/config/local.yaml" <<YAML
whisperx_env_python: "$(python3 -c 'import sys; print(sys.executable)')"
source_folders: ["$work/video"]
transcripts_dir: "$work/out"
manifest_path: "$work/data/manifest.json"
YAML
python3 "$work/tools/orchestrator.py"
out="$work/out/default/prova.md"
cat "$out"
grep -q 'whisperx_engine: "mlx-whisper"' "$out"
grep -q 'ocr_engine: "apple"' "$out"
python3 - "$out" <<'PY'
import sys
text = open(sys.argv[1], encoding="utf-8").read().split("\n---\n", 1)[1]
where = [text.index(w) for w in ("Perché la musica è cultura", "storia", "Il costo è lineare", "matematica")]
assert where == sorted(where), "slide e voce non sono nell'ordine giusto"
PY
