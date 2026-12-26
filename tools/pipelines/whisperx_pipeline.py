"""
Pipeline "voce -> testo". Delega il lavoro pesante a _run_whisperx.py eseguito
dentro whisperx_env (vedi quel file per il motivo). Qui c'e' solo orchestrazione
e formattazione: nessuna dipendenza ML nel processo principale.
"""
import json
import os
import subprocess
import tempfile
from pathlib import Path

from .base import Pipeline, PipelineResult


def _format_timestamp(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


# Impostazioni passate cosi' come sono a _run_whisperx.py, che le spiega.
ENGINE_OPTIONS = ("engine", "vocabulary", "vad_audio_filter")

# Sotto questa quota di parlato la trascrizione lo dice: o il video e' quasi muto,
# o la voce e' coperta dal rumore e il filtro voce l'ha scartata.
LOW_SPEECH = 0.25


class WhisperXPipeline(Pipeline):
    name = "whisperx"

    def run(self, source_file: Path, workdir: Path) -> PipelineResult:
        audio_filter = self.settings.get("audio_filter")
        if not audio_filter:
            return self._transcribe(source_file)
        with tempfile.TemporaryDirectory(dir=workdir) as tmp:
            cleaned = Path(tmp) / "audio.wav"
            clean = subprocess.run(
                ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-i", str(source_file),
                 "-vn", "-af", audio_filter, "-ac", "1", "-ar", "16000", str(cleaned)],
                capture_output=True, text=True,
            )
            if clean.returncode != 0:
                return PipelineResult(False, "Trascrizione (voce)", "",
                                       error=f"ffmpeg (audio_filter) fallito: {clean.stderr[-1500:]}")
            return self._transcribe(cleaned)

    def _transcribe(self, source_file: Path) -> PipelineResult:
        python_bin = self.local_config.get("whisperx_env_python")
        if not python_bin or not Path(python_bin).exists():
            return PipelineResult(False, "Trascrizione (voce)", "",
                                   error=f"whisperx_env_python non trovato: {python_bin}")

        model_size = self.settings.get("model", "small")
        language = self.settings.get("language", "it")
        # Su CPU una lezione lunga supera facilmente l'ora: il limite serve solo
        # a non restare bloccati per sempre su un file.
        timeout_minutes = self.settings.get("timeout_minutes", 360)
        options = {k: self.settings[k] for k in ENGINE_OPTIONS if self.settings.get(k)}
        script = str(Path(__file__).parent / "_run_whisperx.py")

        try:
            proc = subprocess.run(
                [python_bin, script, str(source_file), model_size, language, json.dumps(options)],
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
        metadata = {"whisperx_engine": data.get("engine"), "whisperx_model": model_size, "whisperx_language": data.get("language")}
        seconds, speech = data.get("seconds"), data.get("speech_seconds")
        if seconds and speech is not None:
            metadata["speech_seconds"], metadata["audio_seconds"] = round(speech), round(seconds)
            if speech < seconds * LOW_SPEECH:
                markdown = (f"*(attenzione: voce riconosciuta in {round(speech)} secondi su "
                            f"{round(seconds)}. Se nel video si parla di piu', prova `audio_filter`: "
                            f"vedi README)*\n\n{markdown}")
        return PipelineResult(True, "Trascrizione (voce)", markdown, extra_metadata=metadata,
                               entries=[[seg["start"], line] for seg, line in zip(data["segments"], lines)])
