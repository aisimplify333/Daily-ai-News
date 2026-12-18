import json
from pathlib import Path
import tempfile
import unittest

from cast_handoff import cast_file, connect, digest


class HandoffTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.date = '2026-12-18'
        folder = self.root / 'distribution' / self.date
        (folder / 'cast-promo').mkdir(parents=True)
        (self.root / 'episode_audio').mkdir()
        self.master = self.root / 'episode_audio' / f'podcast_{self.date}.upgrade-review.json'
        self.master.write_text(json.dumps(dict(date=self.date, audio_sha256='a'*64)))
        self.movie = folder / 'cast-promo' / 'cast_clip.mp4'
        self.movie.write_bytes(b'fixture')
        self.audit = self.movie.with_name('review.json')
        self.audit.write_text(json.dumps(dict(duration=37, clip_sha256=digest(self.movie), audio_sha256='a'*64)))
        self.packet = folder / 'package.json'
        self.packet.write_text(json.dumps(dict(date=self.date, clip_file=None, spotify_native_status={'clip_upload':'unverified'})))

    def test_link_is_idempotent_and_keeps_native_status(self):
        connect(self.root, self.date)
        data = json.loads(self.packet.read_text())
        self.assertEqual(data['clip_file'], self.movie.relative_to(self.root).as_posix())
        self.assertEqual(data['spotify_native_status']['clip_upload'], 'unverified')
        connect(self.root, self.date)
        self.assertEqual(data, json.loads(self.packet.read_text()))

    def test_replaced_media_is_rejected(self):
        self.movie.write_bytes(b'other footage')
        self.assertIsNone(cast_file(self.root, self.date))
        with self.assertRaises(ValueError):
            connect(self.root, self.date)
        self.assertIsNone(json.loads(self.packet.read_text())['clip_file'])

    def test_wrong_master_or_missing_receipt_is_unverified(self):
        for record in [dict(audio_sha256='b'*64,date=self.date), dict(audio_sha256='a'*64,date='2026-12-17')]:
            self.master.write_text(json.dumps(record))
            self.assertIsNone(cast_file(self.root, self.date))
        self.master.unlink()
        self.assertIsNone(cast_file(self.root, self.date))
