"""
Pipeline "testo a schermo -> testo". Usa ffmpeg (estrazione fotogrammi) e
tesseract (OCR), entrambi nativi macOS installati via Homebrew. Pensata per
contenuti con slide (es. Master CS), non per video di solo movimento.

Dedup: slide identiche restano a schermo per minuti, quindi confrontiamo ogni
fotogramma col testo OCR del precedente e teniamo solo i cambi, con il loro
timestamp di comparsa. La stessa slide viene letta ogni volta con qualche
lettera diversa: vedi same_slide().
"""
import difflib
import re
import subprocess
import tempfile
from pathlib import Path

from .base import Pipeline, PipelineResult


def _format_timestamp(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


AUDIO_ONLY = "does not contain any stream"  # cosi' ffmpeg dice "non ci sono immagini"


def _words(text: str) -> list:
    """Parole di almeno 4 lettere e numeri: il resto e' spesso rumore dell'OCR."""
    return [w for w in re.findall(r"\w+", text.lower())
            if len(w) >= 4 or any(c.isdigit() for c in w)]


def same_slide(text: str, last_text: str) -> bool:
    """La stessa slide riletta con piccoli errori, senza niente di nuovo.

    Nel dubbio risponde no: meglio un doppione che una slide persa. Basta una
    parola nuova (un punto elenco appena comparso) o un numero diverso.
    """
    if text == last_text:
        return True
    new, old = _words(text), _words(last_text)
    if not new or len(new) < len(old) / 2:
        return False
    known = set(old)
    for word in set(new) - known:
        if any(c.isdigit() for c in word):
            return False
        if not difflib.get_close_matches(word, known, n=1, cutoff=0.75):
            return False
    return True


class OCRPipeline(Pipeline):
    name = "ocr"

    def run(self, source_file: Path, workdir: Path) -> PipelineResult:
        interval = self.settings.get("frame_interval_seconds", 15)
        lang = self.settings.get("language", "ita")

        with tempfile.TemporaryDirectory(dir=workdir) as tmp:
            tmp = Path(tmp)
            # round=up: il fotogramma N e' quello che si vede a N*interval secondi.
            # Senza, ffmpeg prende quello di mezzo intervallo dopo.
            extract = subprocess.run(
                ["ffmpeg", "-hide_banner", "-v", "error", "-i", str(source_file), "-vf", f"fps=1/{interval}:round=up",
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
            last_text = ""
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
                if text and not same_slide(text, last_text):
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
