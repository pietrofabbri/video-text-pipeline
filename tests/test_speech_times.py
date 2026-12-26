"""
Tempi della voce: dall'audio senza silenzi a quelli del video. Nessun modello.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "pipelines"))
from _run_whisperx import original_times, split_long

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

    def test_a_long_line_is_split_at_the_end_of_sentences(self):
        lines = split_long(10, 40, " Prima frase corta. Seconda frase che e' lunga il doppio. Terza? ")
        self.assertEqual([t for *_, t in lines], ["Prima frase corta.", "Seconda frase che e' lunga il doppio.", "Terza?"])
        self.assertEqual(lines[0][0], 10)
        self.assertAlmostEqual(lines[-1][1], 40)
        self.assertTrue(all(a[1] == b[0] and a[0] < a[1] for a, b in zip(lines, lines[1:])))

    def test_a_short_line_or_one_sentence_stays_whole(self):
        self.assertEqual(len(split_long(0, 8, "Una. Due.")), 1)
        self.assertEqual(len(split_long(0, 30, "Costa 3.5 euro al litro")), 1)


if __name__ == "__main__":
    unittest.main()
