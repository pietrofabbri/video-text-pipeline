"""
Questo script NON viene eseguito dal python di sistema: viene lanciato come
sottoprocesso dal python dentro whisperx_env (l'unico che ha i motori ML
installati). E' l'unico punto di contatto tra l'orchestratore leggero e l'ambiente
ML pesante: se un domani sposti/aggiorni whisperx_env, cambi solo il percorso in
config/local.yaml, non questo codice.

Uso: python3 _run_whisperx.py <file_audio_o_video> <modello> <lingua> [motore]

Motore: "faster-whisper" (processore), "mlx-whisper" (scheda grafica dei Mac con chip
Apple) oppure "auto", il predefinito: mlx-whisper se e' installato, altrimenti
faster-whisper. Il modello e' lo stesso, quindi anche la qualita'.

Stampa su stdout un JSON: {"segments": [{"start":.., "end":.., "text":".."}, ...],
"language": .., "engine": motore usato, "seconds": durata dell'audio,
"speech_seconds": quanto ne ha tenuto il filtro voce}
"""
import importlib.util
import json
import platform
import sys

RATE = 16000
PAD = 0.4   # secondi tenuti prima e dopo ogni pezzo di voce
MLX_MODELS = {"large-v3-turbo": "mlx-community/whisper-large-v3-turbo",
              "turbo": "mlx-community/whisper-large-v3-turbo"}


def choose_engine(wanted):
    if wanted != "auto":
        return wanted
    apple = platform.system() == "Darwin" and platform.machine() == "arm64"
    return "mlx-whisper" if apple and importlib.util.find_spec("mlx_whisper") else "faster-whisper"


def with_faster_whisper(speech, model, language):
    from faster_whisper import WhisperModel
    found, _ = WhisperModel(model, device="cpu", compute_type="int8").transcribe(speech, language=language)
    return [(s.start, s.end, s.text) for s in found]


def with_mlx(speech, model, language):
    import mlx_whisper
    found = mlx_whisper.transcribe(speech, language=language,
                                   path_or_hf_repo=MLX_MODELS.get(model, f"mlx-community/whisper-{model}-mlx"))
    return [(s["start"], s["end"], s["text"]) for s in found["segments"]]


ENGINES = {"faster-whisper": with_faster_whisper, "mlx-whisper": with_mlx}


def original_times(start, end, chunks):
    """Dai tempi dell'audio senza silenzi a quelli del video. chunks: [(inizio, fine)] in secondi.

    Un pezzo di voce comincia PAD secondi prima della voce, e i tempi del modello ballano un
    poco: vicino a una pausa si sceglie il lato dove c'e' davvero la frase. Senza, una frase
    detta dopo una pausa lunga finirebbe sotto la schermata di prima."""
    first = last = None
    done = 0.0
    for i, (a, b) in enumerate(chunks):
        length = b - a
        final = i == len(chunks) - 1
        if first is None and (final or start < done + length - PAD or end <= done + length):
            first = a + min(max(start - done, PAD if a > 0 else 0), length)
        if last is None and (final or end <= done + length + PAD):
            last = a + min(max(end - done, 0), length)
        done += length
    return first, max(first, last)


def transcribe(engine, path, model, language):
    """Si toglie il silenzio, si trascrive il resto, si rimettono i tempi: uguale per tutti i motori."""
    import numpy as np
    from faster_whisper.audio import decode_audio
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    audio = decode_audio(path, sampling_rate=RATE)
    chunks = get_speech_timestamps(audio, VadOptions(speech_pad_ms=int(PAD * 1000)))
    if not chunks:
        return [], len(audio) / RATE, 0
    speech = np.concatenate([audio[c["start"]:c["end"]] for c in chunks])
    seconds = [(c["start"] / RATE, c["end"] / RATE) for c in chunks]
    found = [(*original_times(a, b, seconds), text) for a, b, text in ENGINES[engine](speech, model, language)]
    return found, len(audio) / RATE, len(speech) / RATE


def main():
    path, model, language = sys.argv[1:4]
    engine = choose_engine(sys.argv[4] if len(sys.argv) > 4 else "auto")
    if engine not in ENGINES:
        sys.exit(f"motore sconosciuto: {engine} (ci sono: auto, {', '.join(ENGINES)})")
    found, seconds, speech = transcribe(engine, path, model, language)
    print(json.dumps({"segments": [{"start": a, "end": b, "text": t.strip()} for a, b, t in found],
                      "language": language, "engine": engine,
                      "seconds": seconds, "speech_seconds": speech}, ensure_ascii=False))


if __name__ == "__main__":
    main()
