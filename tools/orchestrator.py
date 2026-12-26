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
    python3 orchestrator.py --only whisperx    # prova una sola pipeline: scrive un file
                                               # a parte e non segna il video come fatto

Aggiungere una pipeline: scrivi tools/pipelines/<nome>.py con una classe che
eredita da Pipeline (vedi pipelines/base.py), registrala in PIPELINE_REGISTRY
qui sotto, e referenziala per nome in config/pipelines.yaml. Nient'altro cambia.
"""
import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
from manifest import Manifest, file_hash, write_atomic
from pipelines.base import PipelineResult
from pipelines.whisperx_pipeline import WhisperXPipeline
from pipelines.ocr_pipeline import OCRPipeline

PIPELINE_REGISTRY = {
    "whisperx": WhisperXPipeline,
    "ocr": OCRPipeline,
}

SOURCE_EXTENSIONS = {".mov", ".mp4", ".m4a", ".mp3", ".wav", ".mkv"}
BASE_DIR = Path(__file__).parent.parent


def load_config():
    # pipelines.local.yaml (fuori da git) serve per categorie con nomi privati.
    pipelines_path = BASE_DIR / "config" / "pipelines.local.yaml"
    if not pipelines_path.exists():
        pipelines_path = BASE_DIR / "config" / "pipelines.yaml"
    pipelines_cfg = yaml.safe_load(pipelines_path.read_text(encoding="utf-8"))
    local_path = BASE_DIR / "config" / "local.yaml"
    if not local_path.exists():
        sys.exit("Manca config/local.yaml — copia config/local.yaml.example e adattalo.")
    local_cfg = yaml.safe_load(local_path.read_text(encoding="utf-8"))
    return pipelines_cfg, local_cfg


def category_for(path: Path, pipelines_cfg: dict):
    path_str = str(path)
    for name, cfg in (pipelines_cfg.get("categories") or {}).items():
        if cfg.get("match", name) in path_str:
            return name, cfg
    return "default", pipelines_cfg["default"]


def slugify(name: str) -> str:
    keep = "".join(c if c.isalnum() else "-" for c in name.lower())
    while "--" in keep:
        keep = keep.replace("--", "-")
    return keep.strip("-") or "file"


def transcript_hash(path: Path):
    """L'impronta scritta in cima a una trascrizione gia' esistente (o None)."""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
        if line == "---":
            break
        if line.startswith("source_hash:"):
            return line.split(":", 1)[1].strip().strip("'\"")
    return None


def output_path_for(source_file: Path, category: str, h: str,
                    transcripts_dir: Path, manifest: Manifest) -> Path:
    """Un contenuto tiene sempre il suo file; due video omonimi ne hanno due."""
    known = manifest.output_path(h)
    if known and Path(known).exists() and transcript_hash(Path(known)) == h:
        return Path(known)
    out_dir = transcripts_dir / slugify(category)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{slugify(source_file.stem)}.md"
    if path.exists() and transcript_hash(path) != h:
        path = path.with_name(f"{path.stem}-{h[:8]}.md")
    return path


def run_pipeline(name: str, source_file: Path, settings: dict, local_cfg: dict,
                 workdir: Path) -> PipelineResult:
    """Un errore imprevisto ferma questa pipeline, non tutta la notte di lavoro."""
    if name not in PIPELINE_REGISTRY:
        return PipelineResult(False, name, "", error=f"pipeline sconosciuta: {name}")
    try:
        return PIPELINE_REGISTRY[name](settings, local_cfg).run(source_file, workdir=workdir)
    except Exception as e:
        return PipelineResult(False, name, "", error=f"{type(e).__name__}: {e}")


def find_source_files(local_cfg: dict):
    for folder in local_cfg.get("source_folders", []):
        folder = Path(folder)
        if not folder.exists():
            print(f"[avviso] cartella non trovata: {folder}")
            continue
        yield from sorted(p for p in folder.rglob("*") if p.suffix.lower() in SOURCE_EXTENSIONS
                          and not p.name.startswith("._"))  # file di servizio di macOS


def build_timeline(results: list) -> str:
    """Le pipeline intrecciate nel tempo: ogni schermata, poi cio' che si e' detto mentre c'era.

    A parita' di istante vengono prima i pezzi con un titolo, cioe' le schermate."""
    pieces = [piece for r in results for piece in r.entries]
    return "\n\n".join(text for _, text in
                       sorted(pieces, key=lambda piece: (piece[0], not piece[1].startswith("#"))))


def build_markdown(source_file: Path, category: str, results: list, extra_meta: dict,
                   timeline: bool = False) -> str:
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
        lines.append(f"{k}: {json.dumps(v, ensure_ascii=False)}")  # JSON e' YAML valido
    lines.append("---")
    lines.append(f"\n# {source_file.stem}\n")
    if timeline and len(results) > 1 and all(r.success and r.entries for r in results):
        lines += ["## " + " + ".join(r.section_title for r in results) + "\n", build_timeline(results), ""]
        return "\n".join(lines)
    for r in results:
        lines.append(f"## {r.section_title}\n")
        if not r.success:
            lines.append(f"*(errore: {r.error})*\n")
        lines.append(r.content_markdown)
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--only", type=str, default=None, choices=sorted(PIPELINE_REGISTRY),
                         help="prova solo questa pipeline, senza segnare il file come fatto")
    parser.add_argument("--file", type=str, default=None,
                         help="elabora solo questo file specifico (utile per test/debug)")
    args = parser.parse_args()

    pipelines_cfg, local_cfg = load_config()
    manifest = Manifest(BASE_DIR / local_cfg["manifest_path"])
    # BASE_DIR conta solo per i percorsi relativi: quelli assoluti restano come sono.
    transcripts_dir = BASE_DIR / local_cfg["transcripts_dir"]
    transcripts_dir.mkdir(parents=True, exist_ok=True)

    sources = [Path(args.file)] if args.file else find_source_files(local_cfg)

    processed = 0
    failed = 0
    for source_file in sources:
        if args.limit is not None and processed >= args.limit:
            break

        category, cat_cfg = category_for(source_file, pipelines_cfg)
        try:
            h = file_hash(source_file)
        except OSError as e:
            print(f"[avviso] file non leggibile, saltato: {source_file} ({e})")
            failed += 1
            continue

        if manifest.is_done(h) and not args.force:
            continue

        print(f"[{category}] {source_file.name}")
        pipeline_names = [args.only] if args.only else cat_cfg["pipelines"]
        results = []
        for pname in pipeline_names:
            print(f"  -> {pname}...")
            settings = cat_cfg.get(pname) or {}
            partial = manifest.partial_path(h, pname, settings)
            if partial.exists() and not args.force and not args.only:
                # Una trascrizione puo' costare ore: non si rifa' perche' e' fallito l'OCR.
                result = PipelineResult(**json.loads(partial.read_text(encoding="utf-8")))
                print("     gia' riuscita al lancio precedente")
            else:
                result = run_pipeline(pname, source_file, settings, local_cfg, transcripts_dir)
                if result.success and not args.only:
                    partial.parent.mkdir(exist_ok=True)
                    write_atomic(partial, json.dumps(asdict(result), ensure_ascii=False))
            results.append(result)
            print(f"     {'ok' if result.success else 'ERRORE: ' + result.error}")

        ok = all(r.success for r in results)
        processed += 1
        failed += not ok

        out_path = output_path_for(source_file, category, h, transcripts_dir, manifest)
        markdown = build_markdown(source_file, category, results, {"source_hash": h},
                                  timeline=bool(cat_cfg.get("timeline")))
        if args.only:
            write_atomic(out_path.with_name(f"{out_path.stem}.only-{args.only}.md"), markdown)
            continue
        if not ok and manifest.is_done(h) and out_path.exists():
            print("     tengo la trascrizione buona che c'era gia'")
            continue
        write_atomic(out_path, markdown)
        manifest.mark(h, status="done" if ok else "error",
                      source_path=str(source_file), output_path=str(out_path))
        if ok:
            manifest.drop_partials(h)

    print(f"\nElaborati: {processed} file. Con errori: {failed}.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
