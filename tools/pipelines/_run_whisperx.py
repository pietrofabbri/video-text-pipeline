"""
Questo script NON viene eseguito dal python di sistema: viene lanciato come
sottoprocesso dal python dentro whisperx_env (l'unico che ha i motori ML
installati). E' l'unico punto di contatto tra l'orchestratore leggero e l'ambiente
ML pesante: se un domani sposti/aggiorni whisperx_env, cambi solo il percorso in
config/local.yaml, non questo codice.

Uso: python3 _run_whisperx.py <file_audio_o_video> <modello> <lingua> [opzioni in JSON]

Opzioni (tutte facoltative):
  engine            "auto" (predefinito), "faster-whisper", "mlx-whisper", "parakeet-mlx".
                    "auto" usa mlx-whisper sui Mac con chip Apple, se installato: va sulla scheda grafica.
  vocabulary        parole che ci si aspetta di sentire (nomi, sigle)
  audio_filter      filtro ffmpeg applicato all'audio prima di tutto
  vad_audio_filter  filtro ffmpeg usato solo per trovare dove si parla: si trascrive l'audio originale

Stampa su stdout un JSON: {"segments": [{"start":.., "end":.., "text":".."}, ...], "engine": motore usato,
"seconds": durata dell'audio, "speech_seconds": quanto ne ha tenuto il filtro voce}
"""
import importlib.util
import json
import platform
import subprocess
import sys

RATE = 16000
MLX = {m: f"mlx-community/whisper-{m}" for m in ("large-v3-turbo", "turbo")}
VOCABULARY_CHARS = 600   # Whisper legge al massimo 224 pezzi di parola: il resto verrebbe tagliato


def choose_engine(wanted):
    if wanted != "auto":
        return wanted
    apple = platform.system() == "Darwin" and platform.machine() == "arm64"
    return "mlx-whisper" if apple and importlib.util.find_spec("mlx_whisper") else "faster-whisper"


def load_audio(path, audio_filter=None):
    import numpy as np
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-vn"]
    cmd += ["-af", audio_filter] if audio_filter else []
    run = subprocess.run(cmd + ["-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"], capture_output=True)
    if run.returncode:
        sys.exit("ffmpeg: " + run.stderr.decode(errors="replace")[-1500:])
    return np.frombuffer(run.stdout, np.int16).astype(np.float32) / 32768


def vocabulary_text(words):
    text = ""
    for w in dict.fromkeys(words or []):
        if len(text) + len(w) + 2 > VOCABULARY_CHARS:
            break
        text += (", " if text else "") + w
    return text or None


def with_whisper(engine, model_name, language, audio, listen, vocabulary):
    """Si toglie il silenzio, si trascrive il resto, si rimettono i tempi giusti. Uguale per i due motori."""
    import numpy as np
    from faster_whisper.vad import SpeechTimestampsMap, get_speech_timestamps

    chunks = get_speech_timestamps(listen)
    if not chunks:
        return [], 0
    speech = np.concatenate([audio[c["start"]:c["end"]] for c in chunks])
    if engine == "mlx-whisper":
        import mlx_whisper
        found = mlx_whisper.transcribe(speech, path_or_hf_repo=MLX.get(model_name, f"mlx-community/whisper-{model_name}-mlx"),
                                       language=language, initial_prompt=vocabulary,
                                       condition_on_previous_text=not vocabulary)["segments"]
        found = [(s["start"], s["end"], s["text"]) for s in found]
    else:
        from faster_whisper import WhisperModel
        segments, _ = WhisperModel(model_name, device="cpu", compute_type="int8").transcribe(
            speech, language=language, vad_filter=False, hotwords=vocabulary)
        found = [(s.start, s.end, s.text) for s in segments]
    times = SpeechTimestampsMap(chunks, RATE)
    return ([{"start": times.get_original_time(a), "end": times.get_original_time(b, is_end=True), "text": t.strip()} for a, b, t in found],
            len(speech) / RATE)


def with_parakeet(model_name, path):
    from parakeet_mlx import from_pretrained
    name = model_name if "/" in model_name else f"mlx-community/{model_name}"
    result = from_pretrained(name).transcribe(path, chunk_duration=120.0, overlap_duration=15.0)
    return [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in result.sentences]


def main():
    path, model_name, language = sys.argv[1:4]
    opt = json.loads(sys.argv[4]) if len(sys.argv) > 4 else {}
    engine = choose_engine(opt.get("engine") or "auto")
    audio = load_audio(path, opt.get("audio_filter"))
    seconds = len(audio) / RATE

    if engine == "parakeet-mlx":
        segments = with_parakeet(model_name, path)
        speech = sum(s["end"] - s["start"] for s in segments)
    elif engine in ("faster-whisper", "mlx-whisper"):
        listen = load_audio(path, opt["vad_audio_filter"]) if opt.get("vad_audio_filter") else audio
        segments, speech = with_whisper(engine, model_name, language, audio, listen, vocabulary_text(opt.get("vocabulary")))
    else:
        sys.exit(f"motore sconosciuto: {engine}")
    print(json.dumps({"segments": segments, "language": language, "engine": engine,
                      "seconds": seconds, "speech_seconds": speech}, ensure_ascii=False))


if __name__ == "__main__":
    main()
