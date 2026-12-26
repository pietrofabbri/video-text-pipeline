"""
Voce poco riconosciuta e pulizia dell'audio, con ffmpeg e trascrittore finti.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from pipelines import whisperx_pipeline
from pipelines.whisperx_pipeline import WhisperXPipeline


class SpeechAudioTest(unittest.TestCase):
    def run_pipeline(self, seconds=300, speech=200, ffmpeg_code=0, **settings):
        self.commands = []

        def fake_run(cmd, **kwargs):
            self.commands.append(cmd)
            if cmd[0] == "ffmpeg":
                return mock.Mock(returncode=ffmpeg_code, stderr="filtro sbagliato")
            out = {"segments": [], "language": "it", "seconds": seconds, "speech_seconds": speech}
            return mock.Mock(returncode=0, stdout=json.dumps(out), stderr="")

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(whisperx_pipeline.subprocess, "run", fake_run):
            pipeline = WhisperXPipeline(settings, {"whisperx_env_python": sys.executable})
            return pipeline.run(Path("video.mov"), Path(tmp))

    def test_skipped_speech_is_reported(self):
        result = self.run_pipeline(speech=0)
        self.assertIn("attenzione: voce riconosciuta in 0 secondi su 300", result.content_markdown)
        self.assertEqual(result.extra_metadata["speech_seconds"], 0)

    def test_normal_speech_has_no_warning(self):
        self.assertNotIn("attenzione", self.run_pipeline().content_markdown)

    def test_without_filter_the_video_is_read_directly(self):
        self.run_pipeline()
        self.assertEqual(len(self.commands), 1)
        self.assertIn("video.mov", self.commands[0])

    def test_filter_cleans_the_audio_first(self):
        self.run_pipeline(audio_filter="highpass=f=120")
        clean, transcribe = self.commands
        self.assertIn("highpass=f=120", clean)
        self.assertIn(clean[-1], transcribe)

    def test_engine_setting(self):
        self.run_pipeline()
        self.assertEqual(self.commands[0][-2:], ["auto", "lecture"])
        self.run_pipeline(engine="mlx-whisper", style="plain")
        self.assertEqual(self.commands[0][-2:], ["mlx-whisper", "plain"])

    def test_wrong_filter_is_an_error(self):
        result = self.run_pipeline(audio_filter="boh", ffmpeg_code=1)
        self.assertFalse(result.success)
        self.assertIn("filtro sbagliato", result.error)


if __name__ == "__main__":
    unittest.main()
