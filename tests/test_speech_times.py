"""
Tempi della voce: dall'audio senza silenzi a quelli del video. Nessun modello.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "pipelines"))
from _run_whisperx import original_times

# Voce da 10 a 15 e, dopo un minuto di silenzio, da 75 a 80 (con 0,4 secondi di margine).
CHUNKS = [(9.6, 15.4), (74.6, 80.4)]


class SpeechTimesTest(unittest.TestCase):
    def check(self, start, end, expected):
        got = original_times(start, end, CHUNKS)
        for a, b in zip(got, expected):
            self.assertAlmostEqual(a, b, places=3)

    def test_the_margin_is_not_speech(self):
        self.check(0, 5, (10, 14.6))

    def test_a_sentence_after_a_pause_starts_after_the_pause(self):
        for start in (5.6, 5.8, 6.0):  # il modello non e' preciso al decimo
            self.check(start, 9, (75, 77.8))

    def test_a_sentence_before_a_pause_ends_before_the_pause(self):
        self.check(1, 6.0, (10.6, 15.4))

    def test_a_short_last_word_stays_where_it_is(self):
        self.check(5.5, 5.7, (15.1, 15.3))

    def test_a_sentence_across_the_pause_is_where_most_of_it_is(self):
        self.check(5, 9, (75, 77.8))
        self.check(2, 7, (11.6, 75.8))

    def test_past_the_end(self):
        self.check(11, 99, (79.8, 80.4))

    def test_speech_from_the_first_instant(self):
        self.assertEqual(original_times(0, 2, [(0, 5)]), (0, 2))


if __name__ == "__main__":
    unittest.main()
