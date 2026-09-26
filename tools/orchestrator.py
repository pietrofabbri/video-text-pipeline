#!/usr/bin/env python3
"""
Orchestratore: scansiona le cartelle sorgente configurate, capisce la categoria
di ogni file (da config/pipelines.yaml), lancia le pipeline giuste, scrive una
trascrizione .md con frontmatter YAML in transcripts/, e tiene un registro
(data/manifest.json) per non rilavorare due volte lo stesso file.

Uso:
    python3 orchestrator.py                   # elabora tutto cio' che manca
    python3 orchestrator.py --limit 1          # solo il primo file trovato (per test)
    python3 orchestrator.py --force            # rilavora anche cio' che e' gia' "done"
    python3 orchestrator.py --only whisperx    # esegue solo una pipeline (debug)

Aggiungere una pipeline: scrivi tools/pipelines/<nome>.py con una classe che
eredita da Pipeline (vedi pipelines/base.py), registrala in PIPELINE_REGISTRY
qui sotto, e referenziala per nome in config/pipelines.yaml. Nient'altro cambia.
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
from manifest import Manifest, file_hash
from pipelines.whisperx_pipeline import WhisperXPipeline
from pipelines.ocr_pipeline import OCRPipeline

PIPELINE_REGISTRY = {
    "whisperx": WhisperXPipeline,
    "ocr": OCRPipeline,
}

SOURCE_EXTENSIONS = {".mov", ".mp4", ".m4a", ".mp3", ".wav", ".mkv"}
BASE_DIR = Path(__file__).parent.parent


def load_config():
    pipelines_cfg = yaml.safe_load((BASE_DIR / "config" / "pipelines.yaml").read_text())
    local_path = BASE_DIR / "config" / "local.yaml"
    if not local_path.exists():
        sys.exit("Manca config/local.yaml — copia config/local.yaml.example e adattalo.")
    local_cfg = yaml.safe_load(local_path.read_text())
    return pipelines_cfg, local_cfg


def category_for(path: Path, pipelines_cfg: dict):
    path_str = str(path)
    for name, cfg in pipelines_cfg.get("categories", {}).items():
        if cfg.get("match", name) in path_str:
            return name, cfg
    return "default", pipelines_cfg["default"]


def slugify(name: str) -> str:
    keep = "".join(c if c.isalnum() else "-" for c in name.lower())
    while "--" in keep:
        keep = keep.replace("--", "-")
    return keep.strip("-")


def find_source_files(local_cfg: dict):
    for folder in local_cfg.get("source_folders", []):
        folder = Path(folder)
        if not folder.exists():
            print(f"[avviso] cartella non trovata: {folder}")
            continue
        yield from sorted(p for p in folder.rglob("*") if p.suffix.lower() in SOURCE_EXTENSIONS)


def build_markdown(source_file: Path, category: str, results: list, extra_meta: dict) -> str:
    fm = {
        "source_path": str(source_file),
        "category": category,
        "processed_at": datetime.now(timezone.utc).isoformat(),
        "pipelines": [r.section_title for r in results if r.success],
    }
    for r in results:
        fm.update(r.extra_metadata)
    fm.update(extra_meta)

    lines = ["---"]
    for k, v in fm.items():
        lines.append(f"{k}: {v!r}" if isinstance(v, str) else f"{k}: {v}")
    lines.append("---")
    lines.append(f"\n# {source_file.stem}\n")
    for r in results:
        lines.append(f"## {r.section_title}\n")
        lines.append(r.content_markdown if r.success else f"*(errore: {r.error})*")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--only", type=str, default=None, help="esegui solo questa pipeline")
    parser.add_argument("--file", type=str, default=None,
                         help="elabora solo questo file specifico (utile per test/debug)")
    args = parser.parse_args()

    pipelines_cfg, local_cfg = load_config()
    manifest = Manifest(Path(local_cfg["manifest_path"]))
    transcripts_dir = Path(local_cfg["transcripts_dir"])

    sources = [Path(args.file)] if args.file else find_source_files(local_cfg)

    processed = 0
    for source_file in sources:
        if args.limit is not None and processed >= args.limit:
            break

        category, cat_cfg = category_for(source_file, pipelines_cfg)
        h = file_hash(source_file)

        if manifest.is_done(h) and not args.force:
            continue

        print(f"[{category}] {source_file.name}")
        pipeline_names = cat_cfg["pipelines"] if not args.only else [args.only]
        results = []
        for pname in pipeline_names:
            if pname not in PIPELINE_REGISTRY:
                print(f"  ! pipeline sconosciuta: {pname}")
                continue
            settings = cat_cfg.get(pname, {})
            pipeline = PIPELINE_REGISTRY[pname](settings, local_cfg)
            print(f"  -> {pname}...")
            result = pipeline.run(source_file, workdir=transcripts_dir)
            results.append(result)
            print(f"     {'ok' if result.success else 'ERRORE: ' + result.error}")

        out_dir = transcripts_dir / slugify(category)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{slugify(source_file.stem)}.md"
        out_path.write_text(build_markdown(source_file, category, results, {"source_hash": h}))

        status = "done" if all(r.success for r in results) else "error"
        manifest.mark(h, status=status, source_path=str(source_file), output_path=str(out_path))
        processed += 1

    print(f"\nCompletati: {processed} file.")


if __name__ == "__main__":
    main()
