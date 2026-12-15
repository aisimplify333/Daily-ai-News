import re
from production_resilience import restore_spoken_boundaries, optional_feature

def test_headerless_checkpoint_restores_only_unambiguous_navigation():
    script="ALEX: Cold open.\n[MUSIC]\nALEX: Our first story. One.\nJAMIE: Reply.\nALEX: Our second story. Two.\nALEX: Our third story, Three.\nALEX: So, the question we started with. Close."
    result=restore_spoken_boundaries(script)
    assert re.findall(r'^### SEGMENT (\d)',result,re.M)==['1','2','3','4','5']
    assert '\n'.join(l for l in result.splitlines() if not l.startswith('###'))==script
    assert restore_spoken_boundaries(result)==result
    assert restore_spoken_boundaries('ALEX: Unknown structure.')=='ALEX: Unknown structure.'

def test_feature_provider_outage_keeps_core_without_inventing_research(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    def unavailable(): raise TimeoutError('private provider detail')
    assert optional_feature('core','2026-12-09',unavailable,lambda *a:None)==('core',None)
    report=(tmp_path/'optional_feature_report.json').read_text()
    assert 'private provider detail' not in report
    assert 'omitted_core_preserved' in report

def test_bad_feature_does_not_replace_core(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert optional_feature('core','2026-12-09',lambda:{'source':'verified'},lambda *a:'broken')==('core',None)

def test_complete_recovered_feature_skips_another_research_call(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    script = """ALEX: Jamie, show us the AI transformation.
JAMIE: A sourced practical step.
RUFUS: A measured objection.
ALEX: A useful response.
ALEX: That's Jamie's AI transformation.
"""
    def should_not_run():
        raise AssertionError("complete recovery must not spend another research call")
    assert optional_feature(script, '2026-12-15', should_not_run, lambda *args: None) == (script, None)
    report = (tmp_path/'optional_feature_report.json').read_text()
    assert 'included_recovered' in report

