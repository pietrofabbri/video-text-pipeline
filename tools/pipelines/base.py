"""
Interfaccia comune che ogni pipeline deve rispettare.

Aggiungere un nuovo tipo di contenuto da convertire in testo (es. OCR di PDF,
trascrizione di note vocali, ecc.) significa scrivere UNA classe che implementa
questa interfaccia e registrarla in orchestrator.py: PIPELINE_REGISTRY.
Nessun'altra parte del sistema deve essere toccata. Questo e' cio' che rende
il sistema modulare.
"""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class PipelineResult:
    success: bool
    section_title: str          # es. "Trascrizione (voce)" - diventa un ## nel .md finale
    content_markdown: str       # testo gia' pronto in markdown
    extra_metadata: dict = field(default_factory=dict)  # finisce nel frontmatter YAML
    error: str = ""
    # Lo stesso contenuto a pezzi, [secondi, markdown]: serve a intrecciare le
    # pipeline nel tempo quando la categoria chiede `timeline: true`.
    entries: list = field(default_factory=list)


class Pipeline:
    name: str = "base"

    def __init__(self, settings: dict, local_config: dict):
        self.settings = settings or {}
        self.local_config = local_config

    def run(self, source_file: Path, workdir: Path) -> PipelineResult:
        raise NotImplementedError
