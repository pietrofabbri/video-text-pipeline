# video-text-pipeline

A small, modular orchestrator that turns video/audio files into text —
**both** the spoken content (speech-to-text) and whatever text appears
on screen (slides, captions), via pluggable pipelines.

Born out of a very concrete need: extracting everything useful, in text
form, out of hours of recorded lectures — not just what was said, but
also what was shown on slides during the recording.

## Why

Most transcription tools stop at speech. If your recordings include
slides, whiteboards, or any on-screen text, that information is lost
unless you watch the whole thing again. This project runs **one pipeline
per kind of information** (voice, on-screen text, ...) and merges the
results into a single, readable Markdown file per source video.

## How it works

```
source video/audio
       |
       v
 [ categorize ]  <- config/pipelines.yaml decides which pipelines apply,
       |            based on the file's path
       v
 [ pipeline 1: speech -> text  ]   (WhisperXPipeline / faster-whisper)
 [ pipeline 2: on-screen text  ]   (OCRPipeline: ffmpeg + tesseract or Apple Vision)
 [ pipeline N: ... ]               <- add your own, see below
       |
       v
 transcripts/<category>/<file>.md   (Markdown + YAML frontmatter, one
                                      section per pipeline)
```

Everything already processed is tracked by content hash in
`data/manifest.json`, so re-running the orchestrator is always safe and
never redoes finished work — renaming a source file doesn't fool it,
and interrupting a run loses at most the
pipeline in progress. The
exit code is 1 if any file had errors; those are retried on the next run.

## Design goals

- **Modular**: a pipeline is a class implementing one method,
  `run(source_file, workdir) -> PipelineResult` (see
  `tools/pipelines/base.py`). Adding a new content type — OCR on PDFs,
  transcribing voice notes, whatever — means writing one file and adding
  one line to a registry. Nothing else changes.
- **Portable**: no machine-specific path lives in the tracked code or
  config. `config/pipelines.yaml` (what to do, per category) is generic
  and versioned; `config/local.yaml` (where things live on *this*
  machine) is per-machine and git-ignored. Move to a new computer, or
  run it in Docker: copy the example config, fix the paths, done.
- **Output that outlives the tool**: transcripts are plain Markdown with
  YAML frontmatter — readable by any editor, any note-taking app, any
  future tool, without needing this repo's context.

## Quickstart — native (macOS/Linux)

You need Python 3.10+, [ffmpeg](https://ffmpeg.org) and
[tesseract](https://github.com/tesseract-ocr/tesseract) on your PATH,
plus a Python environment with
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) installed
(a plain `pip install faster-whisper "av<18"` is enough: with newer
PyAV releases faster-whisper 1.2.1 fails on every file — a full
[whisperx](https://github.com/m-bain/whisperX) install works too and
gives you a natural upgrade path to word-level alignment and speaker
diarization later).

```bash
git clone https://github.com/pietrofabbri/video-text-pipeline.git
cd video-text-pipeline
python3 -m venv tools/.venv && source tools/.venv/bin/activate
pip install -r tools/requirements.txt

cp config/local.yaml.example config/local.yaml
# edit config/local.yaml: point whisperx_env_python at your python,
# source_folders at your videos

python3 tools/orchestrator.py --limit 1     # try it on one file first
python3 tools/orchestrator.py               # process everything pending
```

## Quickstart — Docker

No local Python setup needed; faster-whisper, ffmpeg and tesseract are
all baked into the image.

```bash
git clone https://github.com/pietrofabbri/video-text-pipeline.git
cd video-text-pipeline
cp config/local.docker.yaml.example config/local.yaml

docker build -t video-text-pipeline .
docker run --rm \
  -v "$(pwd)/config/local.yaml:/app/config/local.yaml" \
  -v "/path/to/your/videos:/data/source:ro" \
  -v "$(pwd)/output:/data/output" \
  -v video-text-models:/root/.cache/huggingface \
  video-text-pipeline --limit 1
```

The last volume keeps the speech model, so it is downloaded only once.

## Configuring categories

`config/pipelines.yaml` maps a category (matched by a substring of the
source file's path) to a list of pipelines and their settings:

```yaml
categories:
  "lectures":
    match: "lectures"
    pipelines: ["whisperx", "ocr"]
    whisperx: {model: "small", language: "en"}
    ocr: {frame_interval_seconds: 15, language: "eng"}

  "workout-videos":
    match: "workout"
    pipelines: ["whisperx"]     # little to no on-screen text, skip OCR
    whisperx: {model: "small", language: "en"}

default:
  pipelines: ["whisperx"]
  whisperx: {model: "small", language: "en"}
```

If your category names are private, copy `config/pipelines.local.yaml.example`
to `config/pipelines.local.yaml`: it is git-ignored and, when present, is
used instead of `config/pipelines.yaml`. Speech-to-text also accepts
`timeout_minutes` (default 360) for very long recordings.

A voice recorded from far away, in a noisy room, can be mistaken for noise and
skipped. When less than a quarter of the audio is recognised as speech, the
transcript says so. If people do talk in that video, clean the audio first with
any ffmpeg filter:

```yaml
whisperx:
  model: "small"
  language: "en"
  audio_filter: "highpass=f=120,dynaudnorm=f=250:g=15:m=30"
```

With slides, the transcript is easier to study when each screen is followed by
what was said while it was up. Add `timeline: true` to the category:

```yaml
"lectures":
  match: "lectures"
  timeline: true
  pipelines: ["whisperx", "ocr"]
```

A slide that grows one row at a time is written once, complete, at the time it
first appeared. Small reading differences do not repeat it.

A new screen is noticed within `frame_interval_seconds`: lower it for a tighter
match.

On a Mac with an Apple chip two faster or better engines are used on their own
when installed. `engine:` under `whisperx` or `ocr` forces one.

| Install | Where | Effect |
|---|---|---|
| `pip install mlx-whisper` | next to faster-whisper | speech runs on the GPU, same model and quality |
| `pip install ocrmac` (already in `requirements.txt`) | the orchestrator's Python | slides read by Apple Vision, no tesseract needed |

What was tried and left out, with the numbers: `docs/engines.md`.

Speech is transcribed for people who talk in sentences. For short instructions
and repeated counts, as in a movement class, add `style: plain` under `whisperx`.

See `CONVENTIONS.md` for the full spec of categories, output paths and
frontmatter fields, and for how to add a new pipeline.

## Tests

```bash
python3 -m unittest discover -s tests
```

Most run the real orchestrator with fake ffmpeg, tesseract and speech
engine. `test_real_tools.py` builds a short video with slides and reads it
with the real ffmpeg and tesseract (skipped if they are missing); the
speech engine is always fake. GitHub Actions runs them on every push.

## Current limitations

- The speech pipeline uses `faster-whisper` directly rather than the
  full `whisperx` stack, so it does not (yet) do word-level alignment
  or speaker diarization — both are natural next steps, and the
  subprocess boundary in `_run_whisperx.py` is exactly where that
  upgrade would go.
- OCR deduplicates consecutive identical frames but does no layout
  analysis — it works well for slide-style content, less well for
  busy or fast-changing screens.
- Tested at moderate scale (single files up to a few GB) on CPU; there's
  no batching/parallelism across files yet.
- The Docker image is built and tested by GitHub Actions on every push, with
  a synthetic video and the real `base` model
  (`tests/docker_end_to_end.sh`). Real lectures are a different matter: check
  quality and speed on one of yours before launching hours of work.

Issues and pull requests welcome.

## License

MIT — see `LICENSE`.
