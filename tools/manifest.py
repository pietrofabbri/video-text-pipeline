"""
Registro di idempotenza: sapere cosa e' gia' stato processato senza doverlo
rifare. Chiave = hash del contenuto del file (non il nome: se rinomini un video
il sistema se ne accorge e non lo rilavora comunque).
"""
import hashlib
import json
import os
from pathlib import Path


def file_hash(path: Path, block_size: int = 8 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(block_size):
            h.update(chunk)
    return h.hexdigest()


def write_atomic(path: Path, text: str):
    """Scrive tutto o niente: un'interruzione non lascia mai un file a meta'."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


class Manifest:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.data = {}
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
            except ValueError as e:
                raise SystemExit(f"Registro illeggibile, non lo tocco: {self.path} ({e}). "
                                 "Correggilo o spostalo, poi rilancia.")
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def is_done(self, key: str) -> bool:
        return self.data.get(key, {}).get("status") == "done"

    def output_path(self, key: str):
        """Dove sta la trascrizione di questo contenuto, se gia' registrata."""
        return self.data.get(key, {}).get("output_path")

    def partial_path(self, key: str, pipeline: str, settings: dict) -> Path:
        """Dove tenere una parte riuscita di un file che non e' ancora completo.

        Le impostazioni fanno parte del nome: se cambi modello, si rifa'.
        """
        tag = hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()[:8]
        return self.path.parent / "partial" / f"{key}-{pipeline}-{tag}.json"

    def drop_partials(self, key: str):
        for path in (self.path.parent / "partial").glob(f"{key}-*.json"):
            path.unlink()

    def mark(self, key: str, **fields):
        self.data[key] = {**self.data.get(key, {}), **fields}
        write_atomic(self.path, json.dumps(self.data, indent=2, ensure_ascii=False))
