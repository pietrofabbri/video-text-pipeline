FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        tesseract-ocr \
        tesseract-ocr-eng \
        tesseract-ocr-ita \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY tools/requirements.txt tools/requirements-docker.txt ./tools/
RUN pip install --no-cache-dir \
        -r tools/requirements.txt \
        -r tools/requirements-docker.txt

COPY . .

# Bring-your-own config: mount config/local.yaml (see
# config/local.docker.yaml.example), your source videos (read-only) and an
# output folder at run time, e.g.:
#
#   docker run --rm \
#     -v "$(pwd)/config/local.yaml:/app/config/local.yaml" \
#     -v "/path/to/your/videos:/data/source:ro" \
#     -v "$(pwd)/output:/data/output" \
#     video-text-pipeline --limit 1

ENTRYPOINT ["python3", "tools/orchestrator.py"]
