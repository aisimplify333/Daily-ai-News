import json
import tempfile
import unittest
from pathlib import Path
from continuity_corrections import apply_corrections

class CorrectionsTests(unittest.TestCase):
    def test_preserves_order_and_applies_again_to_stale_memory(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'show_memory.json'
            raw=[{'date':'2026-12-01','topics':['keep']},{'date':'2026-12-02','topics':['withdrawn'],'positions':{'rufus':'evidence'}}]
            self.assertEqual(apply_corrections(raw,p),raw)
            (Path(d)/'continuity_corrections.json').write_text(json.dumps({'2026-12-02':{'topics':['corrected']}}))
            got=apply_corrections(raw,p)
            self.assertEqual([x['date'] for x in got],[x['date'] for x in raw])
            self.assertEqual(got[0],raw[0]);self.assertEqual(got[1]['positions'],raw[1]['positions'])
            self.assertEqual(got[1]['topics'],['corrected']);self.assertEqual(raw[1]['topics'],['withdrawn'])
            self.assertEqual(apply_corrections(got,p),got)

    def test_proposed_question_is_not_evidence_of_a_published_poll(self):
        from writer_room_v3_1 import _continuity_fuel
        fuel=_continuity_fuel([{'date':'2026-12-11','listener_question':'Would you trust this agent?','poll_result':{}}])
        callback=fuel['poll_callbacks'][0]
        self.assertIn('Proposed question',callback)
        self.assertIn('No verified native poll publication',callback)
        self.assertNotIn('On 2026-12-11, listeners were asked',callback)
