import json
import tempfile
import unittest
from pathlib import Path

from pydub import AudioSegment
from holiday_audio import DATE, ROOT, prepare_effect, mix_dispatch
from episode_editorial import dated_direction, writer_direction


class ChristmasSpecialTests(unittest.TestCase):
    def test_directions_do_not_leak(self):
        self.assertIn('Christmas', writer_direction(DATE))
        self.assertIn('Secret Santa', dated_direction(DATE, 'jamie_feature_direction'))
        self.assertIn('Claude 3D Builds', dated_direction(DATE, 'jamie_research_direction'))
        self.assertIn('five accurate', dated_direction(DATE, 'planning_direction'))
        for day in ('2026-12-24', '2026-12-28', '2027-12-25'):
            self.assertNotIn('Secret Santa', dated_direction(day, 'jamie_feature_direction'))
            self.assertNotIn('FRIDAY CHRISTMAS SPECIAL', writer_direction(day))

    def test_effects_are_date_scoped_decode_and_hash_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'cue.mp3'
            for name, seconds in [('bells', 1.9), ('gift', 1.4)]:
                audit = {}
                self.assertIsNone(prepare_effect('2026-12-28', name, path, audit))
                self.assertFalse(path.exists())
                self.assertEqual(audit, {})
                self.assertEqual(prepare_effect(DATE, name, path, audit), path)
                clip = AudioSegment.from_file(path)
                self.assertLess(abs(len(clip)/1000-seconds), .15)
                self.assertTrue(clip.rms)
                self.assertLess(clip.max_dBFS, -3)
                self.assertTrue(audit['applied'])
                self.assertEqual(audit['provider'], 'Sound')
                self.assertGreater(audit['effect_dbfs'], -38)
                path.unlink()
            fake = Path(tmp)/'bad'
            fake.mkdir()
            (fake/'manifest.json').write_text((ROOT/'manifest.json').read_text())
            (fake/'bells.mp3').write_bytes(b'not an asset')
            audit = {}
            self.assertIsNone(prepare_effect(DATE, 'bells', path, audit, fake))
            self.assertEqual(audit['reason'], 'holiday_asset_hash_mismatch')
            self.assertFalse(path.exists())

    def test_dispatch_only_in_imagined_matching_scene(self):
        # Existing generated effects serve as a non-speech timing/level fixture;
        # this is not evidence of intelligibility or actual delivery.
        voice = ROOT/'bells.mp3'
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'mix.mp3'
            for day, text in [('2026-12-28', 'Imagine a shipping office.'),
                              (DATE, 'We visited a shipping office.'),
                              (DATE, 'Imagine a bank branch.')]:
                self.assertIsNone(mix_dispatch(day, voice, path, text, {}))
                self.assertFalse(path.exists())
            audit = {}
            self.assertEqual(mix_dispatch(DATE, voice, path,
                                         'Imagine a shipping office on Christmas Day.', audit), path)
            self.assertTrue(audit['applied'])
            self.assertLessEqual(audit['bed_dbfs'], -34)
            self.assertLess(abs(len(AudioSegment.from_file(path))-len(AudioSegment.from_file(voice))), 60)


if __name__ == '__main__':
    unittest.main()
