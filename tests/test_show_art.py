import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from shutil import copyfile
from scripts.rotate_cover_art import rotate
from discovery_art import feature_art, monthly_cover

ROOT = Path(__file__).resolve().parents[1]


class ShowArt(unittest.TestCase):
    def test_promotion_and_rotation_are_separate(self):
        spec = json.loads((ROOT/'growth/brand.json').read_text())
        trio = ROOT / spec['channel']
        self.assertEqual(trio.read_bytes(), (ROOT/'cover.png').read_bytes())
        self.assertEqual(spec['channel'], spec['general_promotion'])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'assets').mkdir()
            for key in ['lead','try_this','global_desk','episode_rotation']:
                copyfile(ROOT/spec[key],root/spec[key])
            (root/'cover.png').write_bytes(b'fixed')
            for day, key in [('2026-12-22','lead'),('2027-01-01','try_this'),('2027-02-01','global_desk')]:
                rotate(root,dt.datetime.fromisoformat(day+'T08:15:00+00:00'))
                self.assertEqual(str(monthly_cover(day,root)),spec[key])
                self.assertEqual((root/'assets/current_cover.png').read_bytes(),(root/spec[key]).read_bytes())
                self.assertEqual((root/'cover.png').read_bytes(),b'fixed')

    def test_standalone_feature_needs_both_boundaries(self):
        for host, text in [('jamie',"That's Jamie's AI transformation."),('rufus','Back to the wider story.')]:
            rows = [{'kind':host+'_entrance','end':4},
                    {'kind':'speech','speaker':'ALEX','text':text,'start':92}]
            clip = {'start':7,'end':40}
            self.assertEqual(feature_art({'rows':rows},clip),Path(f'assets/edge_{host}.png'))
            self.assertIsNone(feature_art({'rows':rows[:1]},clip))
            self.assertIsNone(feature_art({'rows':rows},dict(clip,end=93)))
