"""
Pipeline "voce -> testo". Delega il lavoro pesante a _run_whisperx.py eseguito
dentro whisperx_env (vedi quel file per il motivo). Qui c'e' solo orchestrazione
e formattazione: nessuna dipendenza ML nel processo principale.
"""
import json
import os
import subprocess
from pathlib import Path

from .base import Pipeline, PipelineResult


def _format_timestamp(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


class WhisperXPipeline(Pipeline):
    name = "whisperx"

    def run(self, source_file: Path, workdir: Path) -> PipelineResult:
        python_bin = self.local_config.get("whisperx_env_python")
        if not python_bin or not Path(python_bin).exists():
            return PipelineResult(False, "Trascrizione (voce)", "",
                                   error=f"whisperx_env_python non trovato: {python_bin}")

        model_size = self.settings.get("model", "small")
        language = self.settings.get("language", "it")
        # Su CPU una lezione lunga supera facilmente l'ora: il limite serve solo
        # a non restare bloccati per sempre su un file.
        timeout_minutes = self.settings.get("timeout_minutes", 360)
        script = str(Path(__file__).parent / "_run_whisperx.py")

        try:
            proc = subprocess.run(
                [python_bin, script, str(source_file), model_size, language],
                capture_output=True, text=True, encoding="utf-8",
                timeout=timeout_minutes * 60,
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
        except subprocess.TimeoutExpired:
            return PipelineResult(False, "Trascrizione (voce)", "", 
                                   error=f"timeout dopo {timeout_minutes} minuti")

        if proc.returncode != 0:
            return PipelineResult(False, "Trascrizione (voce)", "",
                                   error=f"whisperx_env fallito: {proc.stderr[-2000:]}")

        try:
            data = json.loads(proc.stdout.strip().splitlines()[-1])
        except Exception as e:
            return PipelineResult(False, "Trascrizione (voce)", "",
                                   error=f"output non valido: {e} :: {proc.stdout[-500:]}")

        lines = []
        for seg in data["segments"]:
            ts = _format_timestamp(seg["start"])
            lines.append(f"**[{ts}]** {seg['text']}")

        markdown = "\n\n".join(lines) if lines else "*(nessun parlato rilevato)*"
        return PipelineResult(
            True, "Trascrizione (voce)", markdown,
            extra_metadata={"whisperx_model": model_size, "whisperx_language": data.get("language")},
        )
