"""
Questo script NON viene eseguito dal python di sistema: viene lanciato come
sottoprocesso dal python dentro whisperx_env (l'unico che ha torch/faster-whisper
installati). E' l'unico punto di contatto tra l'orchestratore leggero e l'ambiente
ML pesante: se un domani sposti/aggiorni whisperx_env, cambi solo il percorso in
config/local.yaml, non questo codice.

Uso: python3 _run_whisperx.py <file_audio_o_video> <model_size> <language>
Stampa su stdout un JSON: {"segments": [{"start":.., "end":.., "text":".."}, ...],
"seconds": durata dell'audio, "speech_seconds": quanto ne ha tenuto il filtro voce}
"""
import sys
import json

def main():
    audio_path, model_size, language = sys.argv[1], sys.argv[2], sys.argv[3]

    from faster_whisper import WhisperModel

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments_iter, info = model.transcribe(audio_path, language=language, vad_filter=True)

    segments = []
    for seg in segments_iter:
        segments.append({"start": seg.start, "end": seg.end, "text": seg.text.strip()})

    print(json.dumps({"segments": segments, "language": info.language,
                      "seconds": info.duration, "speech_seconds": info.duration_after_vad},
                     ensure_ascii=False))

if __name__ == "__main__":
    main()
