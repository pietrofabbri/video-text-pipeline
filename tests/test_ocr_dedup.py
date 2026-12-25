"""
Quando due letture dello schermo sono la stessa slide. Testi inventati, con gli
errori tipici di tesseract.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from pipelines.ocr_pipeline import same_slide

SLIDE = "Il ciclo dell'acqua\n\n• Evaporazione: più calore\n• Condensazione\n\nFigura 2"


class SameSlideTest(unittest.TestCase):
    def test_small_reading_errors_are_the_same_slide(self):
        again = "ll ciclo dell'acqua\n\n¢ Evaporazione: pit calore\ne Condensazlone\n\n~ Figura 2 A)"
        self.assertTrue(same_slide(again, SLIDE))

    def test_a_new_bullet_is_a_new_slide(self):
        self.assertFalse(same_slide(SLIDE + "\n• Pioggia", SLIDE))

    def test_a_different_number_is_a_new_slide(self):
        self.assertFalse(same_slide(SLIDE.replace("2", "3"), SLIDE))

    def test_a_much_shorter_slide_is_a_new_slide(self):
        self.assertFalse(same_slide("Condensazione", SLIDE))

    def test_short_texts_are_compared_exactly(self):
        self.assertTrue(same_slide("A + B", "A + B"))
        self.assertFalse(same_slide("A + C", "A + B"))

    def test_first_slide_is_new(self):
        self.assertFalse(same_slide(SLIDE, ""))


if __name__ == "__main__":
    unittest.main()
