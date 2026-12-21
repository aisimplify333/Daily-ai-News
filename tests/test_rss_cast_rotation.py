"""Regression for December 21's logo fallback on cast months."""
import json
import tempfile
import unittest
from pathlib import Path

from discovery_art import monthly_cover, rss_cover


ROOT = Path(__file__).resolve().parents[1]


class RotationTests(unittest.TestCase):
    def test_all_months_keep_their_design_and_use_feed_size(self):
        schedule = json.loads((ROOT / 'assets/cover_rotation_manifest.json').read_text())
        for month in range(1, 13):
            with self.subTest(month=month):
                original = monthly_cover(f'2026-{month:02d}-22', ROOT)
                chosen = rss_cover(original, ROOT)
                self.assertEqual(chosen.name, schedule['rotation_pattern'][str(month)])
                self.assertNotEqual(chosen.name, 'current_cover.png')
                with (ROOT / chosen).open('rb') as image:
                    header = image.read(24)
                self.assertEqual(header[:8], b'\x89PNG\r\n\x1a\n')
                size = int.from_bytes(header[16:20], 'big')
                self.assertEqual(size, int.from_bytes(header[20:24], 'big'))
                self.assertTrue(1400 <= size <= 3000)

    def test_no_other_host_or_broken_export_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'assets/rss').mkdir(parents=True)
            def png(n):
                return b'\x89PNG\r\n\x1a\n' + bytes(8) + n.to_bytes(4, 'big') * 2
            original = Path('assets/cover_alex.png')
            (root / original).write_bytes(png(1254))
            (root / 'assets/rss/cover_jamie.png').write_bytes(png(2048))
            export = Path('assets/rss/cover_alex.png')
            for bad in (b'', png(1254), png(3001)):
                (root / export).write_bytes(bad)
                self.assertEqual(rss_cover(original, root), Path('assets/cover.png'))
            (root / export).write_bytes(png(2048))
            self.assertEqual(rss_cover(original, root), export)
            (root / original).write_bytes(png(1400))
            self.assertEqual(rss_cover(original, root), original)
