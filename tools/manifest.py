"""
Registro di idempotenza: sapere cosa e' gia' stato processato senza doverlo
rifare. Chiave = hash del contenuto del file (non il nome: se rinomini un video
il sistema se ne accorge e non lo rilavora comunque).
"""
import hashlib
import json
from pathlib import Path


def file_hash(path: Path, block_size: int = 8 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(block_size):
            h.update(chunk)
    return h.hexdigest()


class Manifest:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.data = {}
        if self.path.exists():
            self.data = json.loads(self.path.read_text())

    def is_done(self, key: str) -> bool:
        return self.data.get(key, {}).get("status") == "done"

    def mark(self, key: str, **fields):
        self.data[key] = {**self.data.get(key, {}), **fields}
        self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False))
