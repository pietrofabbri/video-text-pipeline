"""
Un video vero, costruito qui: tre "slide" in italiano lette con ffmpeg e
tesseract veri. Finto e' solo il trascrittore.
"""
import shutil
import subprocess
import unittest
from pathlib import Path

import yaml

import test_orchestrator

FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
SLIDES = ["Perché l'algoritmo è corretto", "Il costo è lineare", "Città e società"]


def ready():
    if not (shutil.which("ffmpeg") and shutil.which("tesseract") and FONT.exists()):
        return False
    langs = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True)
    return "ita" in langs.stdout.split()


@unittest.skipUnless(ready(), "servono ffmpeg, tesseract con l'italiano e il font DejaVu")
class RealToolsTest(unittest.TestCase):
    # Solo gli attrezzi dell'altra prova, senza ripeterne i test.
    base = test_orchestrator.OrchestratorTest
    write_local, write_pipelines = base.write_local, base.write_pipelines
    run_app, outputs = base.run_app, base.outputs
    manifest, statuses = base.manifest, base.statuses

    def setUp(self):
        self.base.setUp(self)
        for name in ["ffmpeg", "tesseract"]:
            (self.bin / name).unlink()
        (self.config / "pipelines.yaml").write_text(yaml.safe_dump({"default": {
            "pipelines": ["whisperx", "ocr"],
            "ocr": {"engine": "tesseract", "language": "ita", "frame_interval_seconds": 15}}}))
        # Il vero trascrittore riceve un video: quello finto non deve leggerlo come testo.
        fake = self.bin / "whisper-python"
        fake.write_text(fake.read_text().replace("open(sys.argv[2]).read()", "'voce'"))

    def ffmpeg(self, *args):
        subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], check=True)

    def slides(self, path, seconds=30):
        parts = []
        for i, text in enumerate(SLIDES):
            (self.root / f"{i}.txt").write_text(text, encoding="utf-8")
            parts += [f"color=white:s=960x540:d={seconds}:r=2,drawtext=fontfile={FONT}:"
                      f"textfile={self.root / f'{i}.txt'}:fontsize=44:x=60:y=200[v{i}]"]
        joined = "".join(f"[v{i}]" for i in range(len(SLIDES)))
        self.ffmpeg("-filter_complex", ";".join(parts) + f";{joined}concat=n={len(SLIDES)}",
                    "-preset", "ultrafast", path)

    def test_slides_are_read_with_their_time(self):
        self.slides(self.videos / "L'unità 1.mp4")
        run = self.run_app()
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        text = self.outputs()[0].read_text(encoding="utf-8")
        for time, slide in zip(["00:00:00", "00:00:30", "00:01:00"], SLIDES):
            self.assertIn(f"**[{time}]**\n\n{slide}", text)

    def test_time_is_when_the_slide_is_on_screen(self):
        self.slides(self.videos / "veloce.mp4", seconds=10)  # cambi a 10 e 20 secondi
        self.run_app()
        text = self.outputs()[0].read_text(encoding="utf-8")
        self.assertIn(f"**[00:00:00]**\n\n{SLIDES[0]}", text)
        self.assertIn(f"**[00:00:15]**\n\n{SLIDES[1]}", text)

    def test_audio_only_file_is_done(self):
        self.ffmpeg("-f", "lavfi", "-i", "sine=d=2", self.videos / "nota.wav")
        self.run_app()
        self.assertEqual(self.statuses(), ["done"])

    def test_broken_video_is_a_short_error(self):
        self.slides(self.root / "intero.mp4")
        (self.videos / "rotto.mp4").write_bytes((self.root / "intero.mp4").read_bytes()[:5000])
        run = self.run_app()
        self.assertEqual(self.statuses(), ["error"])
        self.assertIn("ffmpeg fallito", run.stdout)
        self.assertNotIn("--enable", run.stdout)


if __name__ == "__main__":
    unittest.main()
