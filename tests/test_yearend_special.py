import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from episode_editorial import dated_direction
from yearend_countdown import DATES, audit, cards, expected, insert, rank_in
from yearend_audio import ROOT, prepare, build_sfx, measure
from discovery_art import monthly_cover

CORE = """### SEGMENT 1 — Cold open and welcome
ALEX: Today's actual news.
[MUSIC]
ALEX: The Ledger sponsor.
### SEGMENT 2 — Story One
JAMIE: First fresh story evidence.
### SEGMENT 3 — Story Two
RUFUS: Second fresh story evidence.
### SEGMENT 4 — Story Three
ALEX: Third fresh story evidence.
### SEGMENT 5 — Payoff
ALEX: Today's question for you: What next?
ALEX: What changed. Who wins. What you do next.
"""

class YearEndTests(unittest.TestCase):
    def test_date_isolation_and_recovery(self):
        for date in DATES:
            self.assertIn('countdown',dated_direction(date,'writer_direction').lower())
            new=insert(CORE,date)
            self.assertTrue(audit(new,date)['historical_dialogue_retained'])
            self.assertEqual(audit(new,date)['observed_ranks'],expected(date))
            self.assertEqual(new,insert(new,date))
            self.assertEqual(new.count('### SEGMENT'),5)
            self.assertIn('First fresh story evidence.',new)
            self.assertIn('The Ledger sponsor.',new)
        self.assertEqual(insert(CORE,'2027-01-01'),CORE)
        self.assertEqual(audit(CORE,'2027-01-01'),{})
        self.assertNotIn('year-end',dated_direction('2027-01-01','writer_direction').lower())
        self.assertEqual(sorted(cards()),list(range(1,11)))
        self.assertEqual(rank_in('Number ten on our countdown: AI'),10)
        self.assertIsNone(rank_in('A countdown of numbers'))

    def test_missing_or_altered_rank_is_not_approved(self):
        original=insert(CORE,DATES[0])
        changed=original.replace('ninety-five percent','one hundred percent')
        self.assertFalse(audit(changed,DATES[0])['historical_dialogue_retained'])
        self.assertEqual(insert(changed,DATES[0]),changed)
        self.assertFalse(audit(CORE,DATES[2])['historical_dialogue_retained'])

    def test_music_and_unavailable_sfx(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'music.mp3'
            a={}
            self.assertIsNone(prepare('2027-01-01','intro',p,a))
            self.assertEqual(a,{})
            self.assertEqual(prepare(DATES[0],'intro',p,a),p)
            self.assertTrue(a['applied'])
            self.assertLessEqual(measure(p),3)
            self.assertEqual(a['provider'],'Sound')
            self.assertEqual(prepare(DATES[2],'celebration',p,a),p)
            self.assertTrue(8.5<measure(p)<10)
            r=Path(d)/'none';r.mkdir()
            self.assertIsNone(prepare(DATES[0],'rank',p,{},r))

    def test_effect_receipt_without_key_or_retry(self):
        with tempfile.TemporaryDirectory() as d, patch.dict('os.environ',{'AI_EDGE_PODCAST_ELEVENLABS':''}):
            p=Path(d)/'elevenlabs.json'
            with patch('urllib.request.urlopen') as request:
                build_sfx(d);build_sfx(d)
                request.assert_not_called()
            self.assertEqual(json.loads(p.read_text())['status'],'key_unavailable')

    def test_art_override_only_on_special_dates(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'assets').mkdir()
            (root/'assets/cover_trio_master.png').touch()
            (root/'assets/cover_alex.png').touch()
            (root/'assets/cover_rotation_manifest.json').write_text(json.dumps({'rotation_pattern':{'12':'cover_alex.png'}}))
            self.assertEqual(monthly_cover(DATES[0],root),Path('assets/cover_trio_master.png'))
            self.assertEqual(monthly_cover('2026-12-28',root),Path('assets/cover_alex.png'))
if __name__=='__main__': unittest.main()
