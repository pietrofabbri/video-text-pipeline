#!/usr/bin/env bash
# Prova completa dell'immagine Docker con un video costruito qui: una slide in
# italiano e una voce sintetica, trascritta dal modello vero (lo scarica da
# Hugging Face). La lancia GitHub Actions; in locale: bash tests/docker_end_to_end.sh
# Servono docker, ffmpeg, espeak-ng e il font DejaVu.
set -euo pipefail
cd "$(dirname "$0")/.."
image=video-text-pipeline-test
work=$(mktemp -d)
mkdir -p "$work/video" "$work/output" "$work/models" "$work/config"

espeak-ng -v it -s 130 -w "$work/voce.wav" "Buongiorno a tutti. Oggi parliamo di musica e di storia."
echo "Il costo è lineare" > "$work/slide.txt"
ffmpeg -y -v error -f lavfi -i color=white:s=960x540:r=5 -i "$work/voce.wav" \
  -vf "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:textfile=$work/slide.txt:fontsize=48:x=60:y=200" \
  -shortest "$work/video/prova.mp4"
cp config/local.docker.yaml.example "$work/config/local.yaml"
cat > "$work/config/pipelines.local.yaml" <<'YAML'
default:
  pipelines: ["whisperx", "ocr"]
  whisperx: {model: "base", language: "it"}
  ocr: {frame_interval_seconds: 2, language: "ita"}
YAML

docker build -t "$image" .
run() {
  docker run --rm \
    -v "$work/config/local.yaml:/app/config/local.yaml:ro" \
    -v "$work/config/pipelines.local.yaml:/app/config/pipelines.local.yaml:ro" \
    -v "$work/video:/data/source:ro" \
    -v "$work/output:/data/output" \
    -v "$work/models:/root/.cache/huggingface" \
    "$@"
}
run "$image"
cat "$work"/output/transcripts/default/prova.md
grep -q "Il costo è lineare" "$work"/output/transcripts/default/prova.md
grep -q -i -E "buon ?giorno|musica|storia" "$work"/output/transcripts/default/prova.md

echo "Secondo lancio, senza rete: non deve rifare nulla."
run --network none "$image" | tee "$work/secondo.txt"
grep -q "Elaborati: 0 file" "$work/secondo.txt"
echo "Terzo lancio, senza rete e da capo: il modello e' gia' scaricato."
run --network none "$image" --force
