import unittest
from listener_quality import clean

class DuplicateFeatureTests(unittest.TestCase):
    def test_exact_boundary_and_idempotence(self):
        script = "\n".join(["### SEGMENT 4", "ALEX: Jamie, show us the AI transformation.", "JAMIE: Keep the sourced feature.", "ALEX: That's Jamie's AI transformation.", "### SEGMENT 5", "ALEX: Keep the news recap.", "JAMIE: Okay. My feature today, and I want to be specific about the setting before I explain what surprised me.", "JAMIE: Unsupported extra case.", "ALEX: Today's question for you: Keep?", "ALEX: Follow the show."])
        out = clean(script)
        self.assertNotIn("Unsupported extra case", out)
        self.assertIn("Keep the sourced feature", out)
        self.assertIn("Keep the news recap", out)
        self.assertIn("Follow the show", out)
        self.assertEqual(clean(out), out)
        self.assertEqual(clean(script.replace("ALEX: That's Jamie's AI transformation.", "")), script.replace("ALEX: That's Jamie's AI transformation.", ""))
        self.assertIn("Unsupported extra case", clean(script.replace("### SEGMENT 5", "### SEGMENT 3")))
