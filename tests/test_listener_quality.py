import unittest
from listener_quality import clean

class QualityTests(unittest.TestCase):
    def test_sponsor_preserves_analysis(self):
        s = "ALEX: Watch the actual results. Sponsor break. Jamie, what's the difference between news and action?\nALEX: A short sponsor break for The Ledger. Jamie, what's the difference between news and action?\nJAMIE: The answer."
        got = clean(s)
        self.assertEqual(got.count("what's the difference"), 1)
        self.assertIn('Watch the actual results.', got)
        self.assertIn('The Ledger.', got)
        self.assertEqual(clean(got), got)
    def test_only_bounded_legacy_feature(self):
        s = "ALEX: Jamie, show us the AI transformation.\nJAMIE: Sourced case.\nALEX: That's Jamie's AI transformation.\n### SEGMENT 5\nALEX: Payoff.\nALEX: Right, Jamie has been looking at something specific. Set it up.\nJAMIE: Unsupported hospital results.\nALEX: Today’s question for you: What changed?\nALEX: Closing."
        got = clean(s)
        self.assertNotIn('hospital', got)
        for text in ('Sourced case', 'Payoff.', 'What changed?', 'Closing.'):
            self.assertIn(text, got)
        incomplete=s.replace('Today’s question for you:', 'A different closing:')
        self.assertEqual(clean(incomplete), incomplete)
    def test_unrelated_dialogue_untouched(self):
        s='ALEX: What happens?\nJAMIE: A hospital could use this hypothetically.\nALEX: What happens?'
        self.assertEqual(clean(s), s)
