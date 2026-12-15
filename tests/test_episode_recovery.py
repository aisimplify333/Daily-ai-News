import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import episode_recovery as recovery


def test_production_date_honors_explicit_recovery_date(monkeypatch):
    monkeypatch.setenv("RECOVERY_RUN_DATE", "2026-10-23")
    assert recovery.production_date() == "2026-10-23"
import writer_room_v3_1 as writer
from test_production_contract import SCRIPT, STORIES, BOARD


class RecoveryTests(unittest.TestCase):
    def test_missing_welcome_and_duplicate_ad_are_repaired_idempotently(self):
        script = SCRIPT.replace('Welcome to The AI Edge.', "I'm Alex.").replace(
            '### SEGMENT 4', 'ALEX: The Ledger helps you follow the news. Subscribe at T-H-E-L-E-D-G-R dot I-O.\n### SEGMENT 4')
        def repair(text):
            assessment = writer._assess(text, STORIES, BOARD, {})
            return writer._ensure_connection_elements(writer._normalize_primary_sponsor(
                writer._deterministic_structure_repair(text, assessment, BOARD)), STORIES, BOARD, '2026-09-04')
        result = repair(script)
        self.assertEqual(result, repair(result))
        self.assertEqual(result.lower().count('t-h-e-l-e-d-g-r dot i-o'), 1)
        self.assertIn('A short sponsor break for The Ledger', result)
        self.assertTrue(writer._assess(result, STORIES, BOARD, {})['gate']['welcome_after_music'])
        self.assertIn("I'm Alex.", result)

    def test_recovery_requires_matching_day_and_fresh_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            row = {'published_at': '2026-09-22T10:00:00Z', 'grounded': True, 'facts': ['Synthetic fact']}
            (root/'grounded_story_slate.json').write_text(json.dumps({'date': '2026-09-22', 'selected': [row]*5}))
            (root/'story_slate_decision.json').write_text(json.dumps({'date': '2026-09-22', 'v3_3_debate_board': {'published_title': 'Synthetic title'}}))
            (root/'script_fact_repaired_2026-09-22.txt').write_text(SCRIPT)
            with patch.dict(os.environ, {'EPISODE_RECOVERY_DIR': folder}), patch.object(recovery.dt, 'datetime', wraps=dt.datetime) as clock:
                clock.now.return_value = dt.datetime(2026, 9, 22, 18, tzinfo=dt.timezone.utc)
                self.assertEqual(len(recovery.load_recovery('2026-09-22')['stories']), 5)
                (root/'grounded_story_slate.json').write_text(json.dumps({'date':'2026-09-22','selected':[row]*3}))
                self.assertEqual(len(recovery.load_recovery('2026-09-22')['stories']),3)
                with self.assertRaises(ValueError):
                    recovery.load_recovery('2026-09-23')
                row['published_at'] = '2026-09-19T10:00:00Z'
                (root/'grounded_story_slate.json').write_text(json.dumps({'date': '2026-09-22', 'selected': [row]*5}))
                with self.assertRaises(ValueError):
                    recovery.load_recovery('2026-09-22')

    def test_normal_runs_do_not_use_recovery(self):
        with patch.dict(os.environ, {'EPISODE_RECOVERY_DIR': ''}):
            self.assertIsNone(recovery.load_recovery('2026-09-22'))

    def test_hash_bound_recovery_can_refresh_verified_story_facts(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            date = '2026-09-22'
            script = SCRIPT
            story = {'published_at': '2026-09-22T10:00:00Z', 'grounded': True,
                     'facts': ['Stale live figure'], 'headline': 'Market snapshot'}
            (root/'grounded_story_slate.json').write_text(json.dumps(
                {'date': date, 'selected': [dict(story) for _ in range(3)]}))
            (root/'story_slate_decision.json').write_text(json.dumps(
                {'date': date, 'v3_3_debate_board': {'published_title': 'Old title'}}))
            (root/f'script_fact_repaired_{date}.txt').write_text(script)
            repair_root = root/'producer_desk'/'recovery_edits'
            repair_root.mkdir(parents=True)
            digest = hashlib.sha256(script.encode()).hexdigest()
            (repair_root/f'{date}-{digest}.json').write_text(json.dumps({
                'published_title': 'Verified title',
                'verified_story_overrides': {'0': {
                    'facts': ['Fresh verified figure'],
                    'limitations_or_qualifiers': ['Live observation, not a close']}}
            }))
            with patch.dict(os.environ, {'EPISODE_RECOVERY_DIR': folder}), \
                    patch.object(recovery, '__file__', str(root/'episode_recovery.py')), \
                    patch.object(recovery.dt, 'datetime', wraps=dt.datetime) as clock:
                clock.now.return_value = dt.datetime(2026, 9, 22, 18, tzinfo=dt.timezone.utc)
                restored = recovery.load_recovery(date)
            self.assertEqual(restored['board']['published_title'], 'Verified title')
            self.assertEqual(restored['stories'][0]['facts'], ['Fresh verified figure'])
            self.assertEqual(restored['stories'][0]['limitations_or_qualifiers'],
                             ['Live observation, not a close'])

