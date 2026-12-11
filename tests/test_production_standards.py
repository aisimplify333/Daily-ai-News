import os
import tempfile
import unittest
from pathlib import Path
from production_standards import require_duration, require_script
from production_resilience import optional_feature, feature_ready_for_render

class ProductionStandardsTests(unittest.TestCase):
    def test_runtime_boundary_is_strict_and_old_archive_is_unchanged(self):
        require_duration(1320.001, '2026-12-11')
        require_duration(1000, '2026-12-09')
        for seconds in (1008, 1319.999, 1320):
            with self.assertRaisesRegex(RuntimeError, 'exceed 22'):
                require_duration(seconds, '2026-12-11')

    def test_provider_outage_preserves_core_without_authorizing_omission(self):
        previous = Path.cwd()
        with tempfile.TemporaryDirectory() as temp:
            try:
                os.chdir(temp)
                def unavailable(): raise TimeoutError('private detail')
                with self.assertRaisesRegex(RuntimeError, 'mandatory'):
                    optional_feature('core', '2026-12-12', unavailable, lambda *a: None)
                self.assertEqual(Path('script_feature_blocked_2026-12-12.txt').read_text(), 'core')
                with self.assertRaisesRegex(RuntimeError, 'mandatory'):
                    feature_ready_for_render('core', '2026-12-12')
                self.assertNotIn('private detail', Path('optional_feature_report.json').read_text())
            finally:
                os.chdir(previous)

    def test_length_and_feature_are_separate_requirements(self):
        with self.assertRaisesRegex(RuntimeError, 'Jamie'):
            require_script('ALEX: ' + 'word ' * 4000, '2026-12-12')
        feature = "ALEX: Jamie, show us the AI transformation.\nJAMIE: A useful idea.\nRUFUS: A reply.\nALEX: That's Jamie's AI transformation."
        with self.assertRaisesRegex(RuntimeError, 'Insufficient'):
            require_script(feature, '2026-12-12')
        require_script('ALEX: ' + 'word ' * 3900 + '\n' + feature, '2026-12-12')
