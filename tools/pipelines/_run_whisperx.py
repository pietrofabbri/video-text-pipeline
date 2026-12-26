"""
Questo script NON viene eseguito dal python di sistema: viene lanciato come
sottoprocesso dal python dentro whisperx_env (l'unico che ha i motori ML
installati). E' l'unico punto di contatto tra l'orchestratore leggero e l'ambiente
ML pesante: se un domani sposti/aggiorni whisperx_env, cambi solo il percorso in
config/local.yaml, non questo codice.

Uso: python3 _run_whisperx.py <file_audio_o_video> <modello> <lingua> [motore] [stile]

Motore: "faster-whisper" (processore), "mlx-whisper" (scheda grafica dei Mac con chip
Apple) oppure "auto", il predefinito: mlx-whisper se e' installato, altrimenti
faster-whisper. Il modello e' lo stesso, quindi anche la qualita'.

Stile: "lecture" (predefinito) per chi parla a frasi; "plain" lascia Whisper com'e' di
serie, e va meglio per istruzioni brevi e conteggi ripetuti, come in una lezione di movimento.

Stampa su stdout un JSON: {"segments": [{"start":.., "end":.., "text":".."}, ...],
"language": .., "engine": motore usato, "seconds": durata dell'audio,
"speech_seconds": quanto ne ha tenuto il filtro voce}
"""
import importlib.util
import json
import platform
import re
import sys

RATE = 16000
LONG_PAUSE = 3   # secondi di silenzio vero
NEAR_PAUSE = 3   # secondi: errore possibile dell'orario stimato di una frase
LONG_LINE = 10   # secondi: oltre, una riga si divide a fine frase
PAD = 0.4  # secondi tenuti prima e dopo ogni pezzo di voce
MLX_MODELS = {"large-v3-turbo": "mlx-community/whisper-large-v3-turbo",
              "turbo": "mlx-community/whisper-large-v3-turbo"}

# Whisper imita lo stile di cio' che ha appena scritto: se comincia senza punteggiatura puo'
# andare avanti cosi' per tutta la lezione. Una frase d'esempio lo mette sulla strada giusta. Per
# lo stesso motivo non gli si fa rileggere il testo di prima (condition_on_previous_text): su due
# lezioni vere, un difetto nato a meta' (righe di due parole, frasi inventate) durava fino in fondo.
EXAMPLES = {"it": "Buongiorno a tutti. Oggi vediamo tre punti: il primo, il secondo e il terzo. Cominciamo?",
            "en": "Good morning, everyone. Today we will see three points: the first, the second and the third. Shall we?"}


def choose_engine(wanted):
    if wanted != "auto":
        return wanted
    apple = platform.system() == "Darwin" and platform.machine() == "arm64"
    return "mlx-whisper" if apple and importlib.util.find_spec("mlx_whisper") else "faster-whisper"


def style_options(style, language):
    if style == "plain":
        return {}
    return {"initial_prompt": EXAMPLES.get(language), "condition_on_previous_text": False}


def with_faster_whisper(speech, model, language, options):
    from faster_whisper import WhisperModel
    found, _ = WhisperModel(model, device="cpu", compute_type="int8").transcribe(
        speech, language=language, **options)
    return [(s.start, s.end, s.text) for s in found]


def with_mlx(speech, model, language, options):
    import mlx_whisper
    found = mlx_whisper.transcribe(speech, language=language, **options,
                                   path_or_hf_repo=MLX_MODELS.get(model, f"mlx-community/whisper-{model}-mlx"))
    return [(s["start"], s["end"], s["text"]) for s in found["segments"]]


ENGINES = {"faster-whisper": with_faster_whisper, "mlx-whisper": with_mlx}


def silence(end, start):
    """Tra due pezzi di voce il silenzio e' piu' lungo del vuoto: ognuno ne tiene PAD secondi."""
    return start - end + 2 * PAD


def long_pauses(chunks):
    """Gli istanti dell'audio senza silenzi in cui nel video c'e' una pausa lunga."""
    pauses, done = [], 0.0
    for (a, b), (following, _) in zip(chunks, chunks[1:]):
        done += b - a
        if silence(b, following) > LONG_PAUSE:
            pauses.append(done)
    return pauses


def split_long(start, end, text, pauses=()):
    """Una riga lunga, o che scavalca una pausa lunga, diventa una riga per frase: cosi' la voce
    resta vicina alla sua slide. L'orario di ogni frase e' stimato dalla lunghezza del testo,
    con uno o due secondi di errore; una frase che finisce vicino a una pausa finisce li'."""
    text = text.strip()
    sentences = re.split(r"(?<=[.!?])\s+", text)
    pauses = [p for p in pauses if start + PAD < p < end - PAD]
    if len(sentences) == 1 or (end - start <= LONG_LINE and not pauses):
        return [(start, end, text)]
    letters, done, stops = sum(map(len, sentences)), 0, []
    for sentence in sentences:
        done += len(sentence)
        stops.append(start + (end - start) * done / letters)
    for pause in pauses:
        near = min(range(len(stops) - 1), key=lambda i: abs(stops[i] - pause))
        if abs(stops[near] - pause) <= NEAR_PAUSE:
            stops = [min(t, pause) if i < near else pause if i == near else max(t, pause)
                     for i, t in enumerate(stops)]
    return list(zip([start, *stops], stops, sentences))


def original_times(start, end, chunks):
    """Dai tempi dell'audio senza silenzi a quelli del video. chunks: [(inizio, fine)] in secondi.

    Un pezzo di voce comincia PAD secondi prima della voce, e i tempi del modello ballano un
    poco: vicino a una pausa si sceglie il lato dove c'e' davvero la frase. Senza, una frase
    detta dopo una pausa lunga finirebbe sotto la schermata di prima. Se una frase sta a
    cavallo della pausa, conta il pezzo di voce che ne contiene di piu'."""
    offsets = [0.0]
    for a, b in chunks:
        offsets.append(offsets[-1] + b - a)
    inside = [min(end, offsets[i + 1]) - max(start, offsets[i]) for i in range(len(chunks))]
    most = inside.index(max(inside))
    if most > 0 and inside[most] > 0 and silence(chunks[most - 1][1], chunks[most][0]) > LONG_PAUSE:
        start = max(start, offsets[most])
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


def transcribe(engine, path, model, language, style="lecture"):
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
    lines = [line for segment in ENGINES[engine](speech, model, language, style_options(style, language))
             for line in split_long(*segment, long_pauses(seconds))]
    found = [(*original_times(a, b, seconds), text) for a, b, text in lines]
    return found, len(audio) / RATE, len(speech) / RATE


def main():
    path, model, language = sys.argv[1:4]
    engine = choose_engine(sys.argv[4] if len(sys.argv) > 4 else "auto")
    if engine not in ENGINES:
        sys.exit(f"motore sconosciuto: {engine} (ci sono: auto, {', '.join(ENGINES)})")
    style = sys.argv[5] if len(sys.argv) > 5 else "lecture"
    if style not in ("lecture", "plain"):
        sys.exit(f"stile sconosciuto: {style} (ci sono: lecture, plain)")
    found, seconds, speech = transcribe(engine, path, model, language, style)
    print(json.dumps({"segments": [{"start": a, "end": b, "text": t.strip()} for a, b, t in found],
                      "language": language, "engine": engine,
                      "seconds": seconds, "speech_seconds": speech}, ensure_ascii=False))


if __name__ == "__main__":
    main()
