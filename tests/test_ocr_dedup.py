"""
Dalle letture dello schermo alle slide. Testi inventati, con gli errori tipici della lettura.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from pipelines.slides import find_slides

SLIDE = "Il ciclo dell'acqua\n\n• Evaporazione: più calore\n• Condensazione\n\nFigura 2"
OTHER = "Le nuvole basse\n• Strati\n• Cumuli\n• Nebbia mattutina"


def slides(*texts):
    return find_slides([(i * 5, t) for i, t in enumerate(texts)])


class SlidesTest(unittest.TestCase):
    def test_small_reading_errors_are_the_same_slide(self):
        again = "ll ciclo dell'acqua\n\n¢ Evaporazione: pit calore\ne Condensazlone\n\n~ Figura 2 A)"
        self.assertEqual(slides(SLIDE, again, SLIDE, again), [(0, SLIDE)])

    def test_a_slide_that_grows_is_written_once_and_complete(self):
        rows = ["Il ciclo dell'acqua", "Evaporazione con calore", "Condensazione nelle nuvole", "Pioggia sulla terra"]
        growing = ["\n".join(rows[:n]) for n in (1, 2, 2, 3, 4, 4)]
        self.assertEqual(slides(*growing), [(0, "\n".join(rows))])

    def test_a_row_shown_just_before_the_next_slide_is_kept(self):
        found = slides(SLIDE, SLIDE + "\n• Pioggia", OTHER, OTHER)
        self.assertEqual([t for t, _ in found], [0, 10])
        self.assertIn("Pioggia", found[0][1])

    def test_a_different_number_is_not_lost(self):
        changed = SLIDE.replace("2", "3")
        (_, text), = slides(SLIDE, SLIDE, changed, changed)
        self.assertIn("Figura 2", text)
        self.assertIn("Figura 3", text)

    def test_numbers_that_flicker_on_a_chart(self):
        chart = "Produzione solare e vento\nGennaio Febbraio Marzo Aprile\nFonte: istituto\n"
        reads = [chart + f"{n} {n + 7}" for n in range(100, 113)]
        self.assertEqual(slides(*reads, reads[0]), [(0, reads[0])])

    def test_same_header_different_content(self):
        head = "Corso introduttivo di geografia generale, professor Rossi, dipartimento\n"
        found = slides(*[head + "Fiumi laghi mari"] * 2, *[head + "Montagne colline pianure"] * 2)
        self.assertEqual(found, [(0, head + "Fiumi laghi mari"), (10, "Montagne colline pianure")])

    def test_captions_that_change_on_the_same_slide(self):
        body = "Dalla cellula al tessuto\nMembrana nucleo citoplasma mitocondri ribosomi vacuolo\n"
        captions = ["Ogni parte svolge un compito preciso.", "Insieme formano strutture complesse.",
                    "Servono energia, acqua, nutrimento."]
        self.assertEqual(slides(*[body + c for c in captions]),
                         [(0, body + captions[0]), (5, captions[1]), (10, captions[2])])

    def test_a_caption_added_and_seen_only_once(self):
        (_, text), = slides(SLIDE, SLIDE + "\nOgni goccia compie sempre questo viaggio.", SLIDE)
        self.assertIn("goccia compie", text)

    def test_a_changed_part_that_grows_does_not_bring_back_the_rest(self):
        head = "Corso introduttivo di geografia generale, professor Rossi, dipartimento\n"
        found = slides(*[head + "Fiumi laghi mari"] * 2, head + "Montagne colline pianure",
                       *[head + "Montagne colline pianure\nAltipiani e vulcani"] * 2)
        self.assertEqual(found[1:], [(10, "Montagne colline pianure\nAltipiani e vulcani")])

    def test_short_slides_with_some_words_in_common(self):
        one, two = "Ponte crollato\n(uno dei tanti ponti)", "Strada 99 nord, ponte crollato\ne alcune case spostate\ncomune montano"
        self.assertEqual(slides(one, one, two, two), [(0, one), (10, two)])

    def test_a_much_shorter_slide_is_a_new_slide(self):
        self.assertEqual(len(slides(SLIDE, "Condensazione", "Condensazione")), 2)

    def test_a_slide_seen_only_once(self):
        self.assertEqual(slides(SLIDE, OTHER, SLIDE), [(0, SLIDE), (5, OTHER), (10, SLIDE)])

    def test_two_stray_words_seen_once_are_not_a_slide(self):
        self.assertEqual(slides(SLIDE, "+ Vita perli", "", OTHER), [(0, SLIDE), (15, OTHER)])

    def test_short_texts_are_compared_exactly(self):
        self.assertEqual(slides("A + B", "A + B", "A + C", "A + C"), [(0, "A + B"), (10, "A + C")])

    def test_no_text(self):
        self.assertEqual(slides("", ""), [])


if __name__ == "__main__":
    unittest.main()
