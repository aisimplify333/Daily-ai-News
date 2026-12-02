import unittest
from specialty_audio.mixer import choose_bed

class ConferenceSceneTests(unittest.TestCase):
    def test_reinvent_and_plural_conference_match_approved_family(self):
        for text in ("Imagine you're on the floor at AWS re:Invent 2026", "Imagine one of the biggest cloud conferences of the year"):
            self.assertEqual(choose_bed(text),'conference')
        self.assertIsNone(choose_bed('The conference announced a product.'))
