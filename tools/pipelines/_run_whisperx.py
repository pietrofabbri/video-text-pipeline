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

MLX_MODELS = {"large-v3-turbo": "mlx-community/whisper-large-v3-turbo",
              "turbo": "mlx-community/whisper-large-v3-turbo"}


def choose_engine(wanted):
    if wanted != "auto":
        return wanted
    apple = platform.system() == "Darwin" and platform.machine() == "arm64"
    return "mlx-whisper" if apple and importlib.util.find_spec("mlx_whisper") else "faster-whisper"


def faster_whisper(path, model, language):
    from faster_whisper import WhisperModel

    found, info = WhisperModel(model, device="cpu", compute_type="int8").transcribe(
        path, language=language, vad_filter=True)
    return [(s.start, s.end, s.text) for s in found], info.duration, info.duration_after_vad


def mlx(path, model, language):
    """mlx-whisper non ha il filtro voce: si usa quello di faster-whisper. Si toglie il
    silenzio, si trascrive il resto, si rimettono i tempi del video."""
    import mlx_whisper
    import numpy as np
    from faster_whisper.audio import decode_audio
    from faster_whisper.vad import SpeechTimestampsMap, get_speech_timestamps

    rate = 16000
    audio = decode_audio(path, sampling_rate=rate)
    chunks = get_speech_timestamps(audio)
    if not chunks:
        return [], len(audio) / rate, 0
    speech = np.concatenate([audio[c["start"]:c["end"]] for c in chunks])
    found = mlx_whisper.transcribe(speech, language=language,
                                   path_or_hf_repo=MLX_MODELS.get(model, f"mlx-community/whisper-{model}-mlx"))
    times = SpeechTimestampsMap(chunks, rate)
    return ([(times.get_original_time(s["start"]), times.get_original_time(s["end"], is_end=True), s["text"])
             for s in found["segments"]], len(audio) / rate, len(speech) / rate)


ENGINES = {"faster-whisper": faster_whisper, "mlx-whisper": mlx}


def main():
    path, model, language = sys.argv[1:4]
    engine = choose_engine(sys.argv[4] if len(sys.argv) > 4 else "auto")
    if engine not in ENGINES:
        sys.exit(f"motore sconosciuto: {engine} (ci sono: auto, {', '.join(ENGINES)})")
    found, seconds, speech = ENGINES[engine](path, model, language)
    print(json.dumps({"segments": [{"start": a, "end": b, "text": t.strip()} for a, b, t in found],
                      "language": language, "engine": engine,
                      "seconds": seconds, "speech_seconds": speech}, ensure_ascii=False))


if __name__ == "__main__":
    main()
