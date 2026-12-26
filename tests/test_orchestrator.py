"""
Prove dell'orchestratore, senza video veri: ffmpeg, tesseract e il trascrittore
sono finti (piccoli script), tutto il resto e' il codice vero.

Uso: python3 -m unittest discover -s tests -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent

# Ogni finto programma aggiunge una riga a $CALLS, cosi' si contano i lanci.
FAKE_FFMPEG = """#!{py}
import os, sys
open(os.environ["CALLS"], "a").write("ffmpeg\\n")
out = sys.argv[-1]
for i in range(1, 4):
    open(out % i, "w").write("slide %d" % i)
"""

# Legge il testo dal finto fotogramma. FAKE_TESSERACT: "ko" fallisce sempre,
# "ko-2" solo sul secondo fotogramma.
FAKE_TESSERACT = """#!{py}
import os, sys
open(os.environ["CALLS"], "a").write("tesseract\\n")
mode = os.environ.get("FAKE_TESSERACT", "")
if mode == "ko" or (mode == "ko-2" and sys.argv[1].endswith("000002.png")):
    sys.stderr.write("Error opening data file ita.traineddata")
    sys.exit(1)
print(open(sys.argv[1]).read())
"""

# Prende il posto del python con faster-whisper: riceve lo script e il file.
FAKE_WHISPER = """#!{py}
import json, os, sys
open(os.environ["CALLS"], "a").write("whisper\\n")
if os.environ.get("FAKE_WHISPER") == "ko":
    sys.stderr.write("modello non trovato")
    sys.exit(1)
text = "perché " + open(sys.argv[2]).read()
line = json.dumps({{"segments": [{{"start": 61, "end": 62, "text": text}}], "language": "it"}},
                  ensure_ascii=False)
sys.stdout.buffer.write((line + "\\n").encode("utf-8"))
"""


class OrchestratorTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.app = self.root / "app"
        shutil.copytree(REPO / "tools", self.app / "tools",
                        ignore=shutil.ignore_patterns(".venv", "__pycache__"))
        self.config = self.app / "config"
        self.config.mkdir()
        self.videos = self.root / "video"
        self.videos.mkdir()
        self.out = self.root / "uscita" / "transcripts"
        self.manifest_path = self.root / "registro" / "manifest.json"
        self.calls_path = self.root / "calls"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name, code in [("ffmpeg", FAKE_FFMPEG), ("tesseract", FAKE_TESSERACT),
                           ("whisper-python", FAKE_WHISPER)]:
            exe = self.bin / name
            exe.write_text(code.format(py=sys.executable), encoding="utf-8")
            exe.chmod(0o755)
        self.write_local()
        self.write_pipelines(["whisperx", "ocr"])

    def write_local(self, **changes):
        cfg = {"whisperx_env_python": str(self.bin / "whisper-python"),
               "source_folders": [str(self.videos)],
               "transcripts_dir": str(self.out),
               "manifest_path": str(self.manifest_path), **changes}
        (self.config / "local.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")

    def write_pipelines(self, names, filename="pipelines.yaml"):
        (self.config / filename).write_text(yaml.safe_dump(
            {"categories": {}, "default": {"pipelines": names, "ocr": {"engine": "tesseract"}}}), encoding="utf-8")

    def video(self, name, content):
        path = self.videos / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def run_app(self, *args, cwd=None, **env):
        self.calls_path.write_text("")
        return subprocess.run(
            [sys.executable, str(self.app / "tools" / "orchestrator.py"), *args],
            capture_output=True, text=True, cwd=cwd or self.root, timeout=60,
            env={**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
                 "CALLS": str(self.calls_path), "PYTHONIOENCODING": "utf-8", **env})

    def calls(self):
        return self.calls_path.read_text().split()

    def manifest(self):
        return json.loads(self.manifest_path.read_text(encoding="utf-8"))

    def statuses(self):
        return sorted(e["status"] for e in self.manifest().values())

    def outputs(self):
        return sorted(self.out.rglob("*.md"))

    # --- primo lancio e secondo lancio

    def test_first_run_creates_missing_folders(self):
        self.video("lezione.mp4", "uno")
        run = self.run_app()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.statuses(), ["done"])
        text = self.outputs()[0].read_text(encoding="utf-8")
        self.assertIn("**[00:01:01]** perché uno", text)
        self.assertIn("slide 3", text)

    def test_second_run_redoes_nothing(self):
        self.video("lezione.mp4", "uno")
        self.run_app()
        before = self.outputs()[0].read_bytes()
        run = self.run_app()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.outputs()[0].read_bytes(), before)

    def test_renamed_source_is_not_redone(self):
        video = self.video("lezione.mp4", "uno")
        self.run_app()
        video.rename(self.videos / "altro nome.mp4")
        self.run_app()
        self.assertEqual(self.calls(), [])

    def test_relative_paths_do_not_depend_on_current_folder(self):
        self.write_local(transcripts_dir="./transcripts", manifest_path="./data/manifest.json")
        self.video("lezione.mp4", "uno")
        self.run_app(cwd=self.app)
        self.run_app(cwd=self.root)
        self.assertEqual(self.calls(), [])
        self.assertTrue((self.app / "data" / "manifest.json").exists())

    # --- nomi

    def test_same_name_gives_two_transcripts(self):
        self.video("a/lezione 1.mp4", "uno")
        self.video("b/lezione 1.mp4", "due")
        run = self.run_app()
        self.assertEqual(run.returncode, 0, run.stderr)
        outputs = self.outputs()
        self.assertEqual(len(outputs), 2)
        self.assertEqual(outputs[-1].name, "lezione-1.md")
        joined = "".join(p.read_text(encoding="utf-8") for p in outputs)
        self.assertIn("perché uno", joined)
        self.assertIn("perché due", joined)
        self.assertEqual(len({e["output_path"] for e in self.manifest().values()}), 2)

    def test_force_keeps_the_same_output_names(self):
        self.video("a/lezione.mp4", "uno")
        self.video("b/lezione.mp4", "due")
        self.run_app()
        before = {p: p.read_text(encoding="utf-8").split("# lezione")[1] for p in self.outputs()}
        self.run_app("--force")
        after = {p: p.read_text(encoding="utf-8").split("# lezione")[1] for p in self.outputs()}
        self.assertEqual(before, after)

    def test_transcript_missing_from_the_registry_is_not_overwritten(self):
        self.video("a/lezione.mp4", "uno")
        self.run_app()
        self.manifest_path.unlink()
        shutil.rmtree(self.videos / "a")
        self.video("b/lezione.mp4", "due")
        self.run_app()
        self.assertEqual(len(self.outputs()), 2)

    def test_registry_from_before_with_a_shared_output(self):
        """Prima due omonimi finivano nello stesso file: --force li separa."""
        self.video("a/lezione.mp4", "uno")
        self.video("b/lezione.mp4", "due")
        self.run_app()
        data = self.manifest()
        shared = str(self.out / "default" / "lezione.md")
        for entry in data.values():
            entry["output_path"] = shared
        self.manifest_path.write_text(json.dumps(data))
        for path in self.outputs():
            if str(path) != shared:
                path.unlink()
        self.run_app("--force")
        self.assertEqual(len(self.outputs()), 2)

    def test_quotes_and_accents_in_names(self):
        self.video("L'unità \"prima\" è qui.mp4", "uno")
        run = self.run_app()
        self.assertEqual(run.returncode, 0, run.stderr)
        front = self.outputs()[0].read_text(encoding="utf-8").split("---\n")[1]
        self.assertTrue(yaml.safe_load(front)["source_path"].endswith("L'unità \"prima\" è qui.mp4"))

    def test_macos_companion_files_are_ignored(self):
        self.video("lezione.mp4", "uno")
        self.video("._lezione.mp4", "metadati")
        self.run_app()
        self.assertEqual(len(self.manifest()), 1)

    # --- errori

    def test_tesseract_failure_is_an_error(self):
        self.video("lezione.mp4", "uno")
        run = self.run_app(FAKE_TESSERACT="ko")
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(self.statuses(), ["error"])
        text = self.outputs()[0].read_text(encoding="utf-8")
        self.assertIn("ita.traineddata", text)
        self.assertIn("perché uno", text)
        self.run_app()
        self.assertEqual(self.statuses(), ["done"])

    def test_retry_does_not_transcribe_again(self):
        self.video("lezione.mp4", "uno")
        self.run_app(FAKE_TESSERACT="ko")
        self.run_app()
        self.assertNotIn("whisper", self.calls())
        self.assertIn("perché uno", self.outputs()[0].read_text(encoding="utf-8"))
        self.assertEqual(self.statuses(), ["done"])
        self.assertEqual(list((self.manifest_path.parent / "partial").iterdir()), [])

    def test_changed_settings_transcribe_again(self):
        self.video("lezione.mp4", "uno")
        self.run_app(FAKE_TESSERACT="ko")
        (self.config / "pipelines.yaml").write_text(yaml.safe_dump(
            {"default": {"pipelines": ["whisperx", "ocr"], "whisperx": {"model": "medium"},
                         "ocr": {"engine": "tesseract"}}}))
        self.run_app()
        self.assertIn("whisper", self.calls())

    def test_one_bad_frame_keeps_the_others(self):
        self.video("lezione.mp4", "uno")
        self.run_app(FAKE_TESSERACT="ko-2")
        self.assertEqual(self.statuses(), ["error"])
        text = self.outputs()[0].read_text(encoding="utf-8")
        self.assertIn("slide 1", text)
        self.assertIn("slide 3", text)

    def test_missing_program_does_not_stop_the_other_files(self):
        self.video("a.mp4", "uno")
        self.video("b.mp4", "due")
        (self.bin / "ffmpeg").unlink()
        run = self.run_app(PATH=str(self.bin))
        self.assertEqual(self.statuses(), ["error", "error"], run.stderr)

    def test_unknown_pipeline_is_not_done(self):
        self.write_pipelines(["whisper"])
        self.video("lezione.mp4", "uno")
        self.run_app()
        self.assertEqual(self.statuses(), ["error"])

    def test_failed_force_keeps_the_good_transcript(self):
        self.video("lezione.mp4", "uno")
        self.run_app()
        before = self.outputs()[0].read_bytes()
        run = self.run_app("--force", FAKE_WHISPER="ko")
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(self.outputs()[0].read_bytes(), before)
        self.assertEqual(self.statuses(), ["done"])

    def test_damaged_registry_stops_without_being_overwritten(self):
        self.video("lezione.mp4", "uno")
        self.manifest_path.parent.mkdir(parents=True)
        self.manifest_path.write_text('{"abc": {"sta')
        run = self.run_app()
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("manifest.json", run.stderr)
        self.assertNotIn("Traceback", run.stderr)
        self.assertEqual(self.manifest_path.read_text(), '{"abc": {"sta')

    # --- --only

    def test_only_does_not_mark_the_file_done(self):
        self.video("lezione.mp4", "uno")
        self.run_app("--only", "whisperx")
        self.run_app()
        self.assertIn("ffmpeg", self.calls())
        self.assertEqual(self.statuses(), ["done"])

    def test_only_does_not_overwrite_the_full_transcript(self):
        self.video("lezione.mp4", "uno")
        self.run_app()
        full = self.outputs()[0]
        before = full.read_bytes()
        self.run_app("--only", "whisperx", "--force")
        self.assertEqual(full.read_bytes(), before)
        self.assertEqual(self.statuses(), ["done"])

    def test_only_with_a_wrong_name_is_refused(self):
        self.video("lezione.mp4", "uno")
        run = self.run_app("--only", "whisper")
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(self.outputs(), [])

    # --- configurazione

    def test_private_categories_win(self):
        self.write_pipelines(["whisperx"], "pipelines.local.yaml")
        self.video("lezione.mp4", "uno")
        self.run_app()
        self.assertEqual(self.calls(), ["whisper"])

    def test_examples_use_known_names(self):
        sys.path.insert(0, str(REPO / "tools"))
        from orchestrator import PIPELINE_REGISTRY
        for name in ["pipelines.yaml", "pipelines.local.yaml.example"]:
            cfg = yaml.safe_load((REPO / "config" / name).read_text(encoding="utf-8"))
            for cat in [*cfg["categories"].values(), cfg["default"]]:
                self.assertLessEqual(set(cat["pipelines"]), set(PIPELINE_REGISTRY))


if __name__ == "__main__":
    unittest.main()
