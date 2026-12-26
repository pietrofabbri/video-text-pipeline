"""
Schermate e voce intrecciate nel tempo, e scelta del lettore delle schermate.
"""
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from orchestrator import build_markdown
from pipelines import ocr_pipeline
from pipelines.base import PipelineResult
from pipelines.ocr_pipeline import OCRPipeline, choose_engine

VOICE = PipelineResult(True, "Voce", "tutta la voce", entries=[[0, "primo"], [14.5, "secondo"], [31, "terzo"]])
SCREEN = PipelineResult(True, "Schermo", "tutte le slide", entries=[[0, "### A"], [15, "### B"]])


def body(results, timeline=True):
    return build_markdown(Path("x.mp4"), "c", results, {}, timeline).split("# x\n")[1]


class TimelineTest(unittest.TestCase):
    def test_each_screen_is_followed_by_what_was_said(self):
        text = body([VOICE, SCREEN])
        order = [text.index(w) for w in ("### A", "primo", "secondo", "### B", "terzo")]
        self.assertEqual(order, sorted(order))
        self.assertNotIn("tutta la voce", text)

    def test_off_by_default(self):
        text = body([VOICE, SCREEN], timeline=False)
        self.assertIn("tutta la voce", text)
        self.assertIn("tutte le slide", text)

    def test_nothing_is_lost_when_a_pipeline_fails_or_is_empty(self):
        broken = PipelineResult(False, "Schermo", "", error="rotto", entries=[[0, "### A"]])
        empty = PipelineResult(True, "Schermo", "*(nessun testo)*")
        self.assertIn("rotto", body([VOICE, broken]))
        self.assertIn("tutta la voce", body([VOICE, broken]))
        self.assertIn("nessun testo", body([VOICE, empty]))


class EngineTest(unittest.TestCase):
    def choose(self, platform, installed, wanted="auto", lang="ita"):
        with mock.patch.object(ocr_pipeline.sys, "platform", platform), \
                mock.patch.object(ocr_pipeline.importlib.util, "find_spec", lambda name: installed or None):
            return choose_engine(wanted, lang)

    def test_apple_only_on_a_mac_that_has_it(self):
        self.assertEqual(self.choose("darwin", True), "apple")
        self.assertEqual(self.choose("darwin", False), "tesseract")
        self.assertEqual(self.choose("linux", True), "tesseract")

    def test_a_language_apple_does_not_know_stays_with_tesseract(self):
        self.assertEqual(self.choose("darwin", True, lang="ita+lat"), "tesseract")

    def test_the_setting_wins(self):
        self.assertEqual(self.choose("darwin", True, wanted="tesseract"), "tesseract")

    def run_ocr(self, recognize, **settings):
        def fake_ffmpeg(cmd, **kwargs):
            for i in (1, 2):
                Path(cmd[-1] % i).write_text("")
            return mock.Mock(returncode=0, stderr="")
        languages = []

        class OCR:
            def __init__(self, path, language_preference):
                languages.append(language_preference)

            def recognize(self):
                return recognize()
        module = types.ModuleType("ocrmac")
        module.ocrmac = types.SimpleNamespace(OCR=OCR)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(sys.modules, {"ocrmac": module}), \
                mock.patch.object(ocr_pipeline.subprocess, "run", fake_ffmpeg):
            return OCRPipeline({"language": "ita+eng", **settings}, {}).run(Path("v.mp4"), Path(tmp)), languages

    def test_apple_reads_in_the_right_languages(self):
        result, languages = self.run_ocr(lambda: [("Titolo", 1, ()), ("già così", 1, ())], engine="apple")
        self.assertTrue(result.success)
        self.assertEqual(languages[0], ["it-IT", "en-US"])
        self.assertEqual(result.entries, [[0, "### [00:00:00] Schermo\n\n> Titolo\n> già così"]])
        self.assertEqual(result.extra_metadata["ocr_engine"], "apple")

    def test_an_apple_error_is_reported(self):
        def boom():
            raise ValueError("Vision non parte")
        result, _ = self.run_ocr(boom, engine="apple")
        self.assertFalse(result.success)
        self.assertIn("Vision non parte", result.error)

    def test_unknown_engine(self):
        self.assertIn("boh", OCRPipeline({"engine": "boh"}, {}).run(Path("v.mp4"), Path(".")).error)


if __name__ == "__main__":
    unittest.main()
