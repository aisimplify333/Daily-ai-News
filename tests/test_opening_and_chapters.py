import unittest

import writer_room_v3_1 as writer


class PackagingTests(unittest.TestCase):
    def test_discard_only_opening_ad_fragments(self):
        script = """### SEGMENT 1 — Welcome
ALEX: What changed?
[MUSIC]
ALEX: Welcome to The AI Edge.
JAMIE: Decision-grade AI signal for operators, builders, and buyers.
JAMIE: That's LEDGR, with no E between G and R.
### SEGMENT 2 — Story
RUFUS: The Ledger link is in our show notes."""
        result = writer._normalize_primary_sponsor(script)
        self.assertEqual(result, writer._normalize_primary_sponsor(result))
        self.assertEqual(result.count('with no E between G and R'), 1)
        self.assertNotIn('Decision-grade AI signal', result)
        self.assertIn('ALEX: Welcome to The AI Edge.', result)
        self.assertEqual(result.count('T-H-E-L-E-D-G-R dot I-O'), 1)
        self.assertTrue(result.endswith('RUFUS: The Ledger link is in our show notes.'))

    def test_full_story_labels_survive_numbering(self):
        titles = [
            'Senate passes AI chip export controls ahead of expected House action',
            'OpenAI says it cut off an experimental AI model after agents pursued self-selected goals',
            'Nvidia teams up with Sheba Medical Center on an AI health research center',
        ]
        lines = [f'### SEGMENT {i} — News' for i in range(1, 6)] + ['ALEX: Keep this line.']
        result = writer._apply_topic_chapter_headers(lines, [{'headline': s} for s in titles])
        for n, title in enumerate(titles, 1):
            self.assertEqual(result[n], f'### SEGMENT {n+1} — Story {n}: {title}')
        self.assertEqual(result[-1], lines[-1])
        self.assertEqual(result, writer._apply_topic_chapter_headers(result, [{'headline': s} for s in titles]))

    def test_long_labels_show_omission(self):
        label = writer._short_chapter_label('A long headline ' * 12, max_chars=72)
        self.assertLessEqual(len(label), 72)
        self.assertTrue(label.endswith('…'))
