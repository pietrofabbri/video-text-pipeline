# Conventions

## Output files (transcripts/)

- Path: `transcripts/<category-slug>/<source-filename-slug>.md`
- Category and slug are derived automatically by `orchestrator.py` (see
  `config/pipelines.yaml` for how a file is assigned to a category).
- Two sources with the same name get two files: the second one ends with the
  first 8 characters of its hash (`lesson-1-3fa85f64.md`). A source keeps its
  output file for good, even if it is renamed or re-run.
- `--only <pipeline>` is for trying things out: it writes
  `<name>.only-<pipeline>.md` next to the transcript and never touches the
  transcript or the registry.
- One source file -> one output file. Never merge multiple sources into one
  output: 1:1 traceability is what makes the manifest reliable.

## YAML frontmatter (top of every generated .md)

Always present:
- `source_path`: absolute path of the source file at processing time
- `source_hash`: sha256 of the file content (the manifest key — identifies
  the file regardless of its name)
- `category`: category used (from `config/pipelines.yaml`)
- `processed_at`: UTC timestamp of processing
- `pipelines`: which pipelines produced a section successfully

Fields added by individual pipelines (e.g. `whisperx_model`,
`ocr_frame_interval_seconds`): see each pipeline's code in
`tools/pipelines/` for the exact list.

## Document body

One `##` section per pipeline, in the order it ran (the order of
`pipelines` in `config/pipelines.yaml` for that category). If a pipeline
fails, its section stays and holds the error message (plus whatever was read
before the error): the manifest marks the file `error`, and the next run
retries only what failed, no `--force` needed (what succeeded is kept in
`partial/`, next to the registry, until the file is complete). If a `--force` run fails on a file
that was already done, the good transcript is kept.

With `timeline: true` in the category, the sections are merged into one, in
order of time: each screen, then what was said while it was up. If a pipeline
failed or found nothing, the separate sections stay, so nothing gets lost.

## Categories (config/pipelines.yaml)

A category is identified by a substring (`match`) searched for in the
source file's path. If none matches, `default` is used. Adding a category
never requires touching code — only `config/pipelines.yaml`.

## Adding a pipeline

1. `tools/pipelines/<name>.py` with a class inheriting from `Pipeline`
   (in `base.py`), implementing `run(source_file, workdir) -> PipelineResult`.
2. Register it in `PIPELINE_REGISTRY` inside `tools/orchestrator.py`.
3. Reference it by name in a category's `pipelines` list in
   `config/pipelines.yaml`.
