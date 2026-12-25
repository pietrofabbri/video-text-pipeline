"""
Pipeline "testo a schermo -> testo". Usa ffmpeg (estrazione fotogrammi) e
tesseract (OCR), entrambi nativi macOS installati via Homebrew. Pensata per
contenuti con slide (es. Master CS), non per video di solo movimento.

Dedup: slide identiche restano a schermo per minuti, quindi confrontiamo ogni
fotogramma col testo OCR del precedente e teniamo solo i cambi, con il loro
timestamp di comparsa.
"""
import subprocess
import tempfile
from pathlib import Path

from .base import Pipeline, PipelineResult


def _format_timestamp(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


AUDIO_ONLY = "does not contain any stream"  # cosi' ffmpeg dice "non ci sono immagini"


class OCRPipeline(Pipeline):
    name = "ocr"

    def run(self, source_file: Path, workdir: Path) -> PipelineResult:
        interval = self.settings.get("frame_interval_seconds", 15)
        lang = self.settings.get("language", "ita")

        with tempfile.TemporaryDirectory(dir=workdir) as tmp:
            tmp = Path(tmp)
            extract = subprocess.run(
                ["ffmpeg", "-hide_banner", "-v", "error", "-i", str(source_file), "-vf", f"fps=1/{interval}",
                 "-qscale:v", "3", str(tmp / "frame_%06d.png")],
                capture_output=True, text=True,
            )
            if extract.returncode != 0 and AUDIO_ONLY in extract.stderr:
                # Un file solo audio non e' un errore: non c'e' niente da leggere.
                return PipelineResult(True, "Testo a schermo (OCR)",
                                       "*(file solo audio: nessuno schermo da leggere)*")
            if extract.returncode != 0:
                return PipelineResult(False, "Testo a schermo (OCR)", "",
                                       error=f"ffmpeg fallito: {extract.stderr[-1500:]}")

            frames = sorted(tmp.glob("frame_*.png"))
            entries = []
            last_text = None
            failures = []
            for i, frame in enumerate(frames):
                ocr = subprocess.run(
                    ["tesseract", str(frame), "-", "-l", lang],
                    capture_output=True, text=True,
                )
                if ocr.returncode != 0:
                    failures.append((_format_timestamp(i * interval), ocr.stderr.strip()[-500:]))
                    if len(failures) == 3 and not entries:
                        break  # non e' un fotogramma rovinato: tesseract non funziona
                    continue
                text = ocr.stdout.strip()
                if text and text != last_text:
                    ts = _format_timestamp(i * interval)
                    entries.append((ts, text))
                    last_text = text

        if not entries:
            markdown = "*(nessun testo a schermo rilevato)*"
        else:
            markdown = "\n\n".join(f"**[{ts}]**\n\n{text}" for ts, text in entries)

        error = ""
        if failures:
            error = (f"tesseract fallito su {len(failures)} fotogrammi, "
                     f"il primo a {failures[0][0]}: {failures[0][1]}")
            if not entries:
                markdown = ""

        return PipelineResult(
            not failures, "Testo a schermo (OCR)", markdown,
            extra_metadata={"ocr_language": lang, "ocr_frame_interval_seconds": interval,
                             "ocr_changes_detected": len(entries)},
            error=error,
        )
