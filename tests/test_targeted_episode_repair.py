import copy
import pytest
from pydub.generators import Sine
from targeted_episode_repair import assemble, validate_plan
from review_rendered_episode import audio_response_schema

def fixture():
    rows=[dict(kind='speech',speaker='ALEX',text='old',segment=1,start=1,end=2),
          dict(kind='speech',speaker='JAMIE',text='retained',segment=1,start=3,end=4,overlap_mix={'ms':160}),
          dict(kind='speech',speaker='RUFUS',text='retained too',segment=1,start=3.84,end=5,overlap_mix={'ms':160})]
    plan={'cycle':1,'repairs':[{'first_row':0,'last_row':0,'expected_texts':['old'],'turns':[{'speaker':'ALEX','text':'replacement'}]}]}
    return rows,plan

def test_repair_preserves_samples_overlap_and_moves_timing():
    rows,plan=fixture(); validate_plan(plan,{'rows':rows})
    source=Sine(440).to_audio_segment(duration=6000)
    replacement=Sine(880).to_audio_segment(duration=1500)
    master,timeline,changes=assemble(source,{'rows':rows},plan,lambda *args:(replacement,{},'hash'))
    assert len(master)==6500
    assert master[:1000].raw_data==source[:1000].raw_data
    assert master[2500:].raw_data==source[2000:].raw_data
    assert timeline['rows'][1]['start']==3.5
    assert timeline['rows'][2]['start']==4.34
    assert timeline['rows'][1]['overlap_mix']==rows[1]['overlap_mix']
    assert round(timeline['rows'][1]['end']-timeline['rows'][2]['start'],3)==.16

def test_repair_refuses_wrong_source_or_overlap():
    rows,plan=fixture();bad=copy.deepcopy(plan);bad['repairs'][0]['expected_texts']=['wrong']
    with pytest.raises(ValueError):validate_plan(bad,{'rows':rows})
    bad=copy.deepcopy(plan);bad['repairs'][0].update(first_row=1,last_row=1,expected_texts=['retained'])
    with pytest.raises(ValueError):validate_plan(bad,{'rows':rows})

def test_format_schema_allows_failing_scores():
    schema=audio_response_schema(240)
    score=schema['properties']['upgrade_ratings']['properties']['clarity']['properties']['score']
    assert score['minimum']==0 and score['maximum']==10

def test_scheduled_restore_cannot_publish_superseded_factual_master(tmp_path):
    import json
    from scheduled_recovery import require_not_superseded
    plans=tmp_path/'producer_desk'/'recovery_edits';plans.mkdir(parents=True)
    (plans/'2026-12-14-repair-1.json').write_text(json.dumps({'date':'2026-12-14','source_sha256':'old'}))
    with pytest.raises(RuntimeError,match='targeted repair plan'):
        require_not_superseded('old','2026-12-14',tmp_path)
    require_not_superseded('new','2026-12-14',tmp_path)
    require_not_superseded('old','2026-12-15',tmp_path)


def test_authorized_polish_deletion_preserves_overlap():
    rows,plan=fixture()
    plan.update(date='2026-12-14',cycle=3,owner_authorization='Please produce the highly polished episode')
    plan['repairs'][0].update(turns=[],operation='delete',reason='Repeated explanation')
    validate_plan(plan,{'rows':rows})
    source=Sine(440).to_audio_segment(duration=6000)
    master,timeline,_=assemble(source,{'rows':rows},plan,lambda *args: (_ for _ in ()).throw(AssertionError('No TTS for a cut')))
    assert len(master)==5000
    assert master[1000:].raw_data==source[2000:].raw_data
    assert round(timeline['rows'][0]['end']-timeline['rows'][1]['start'],3)==.16
    plan.pop('owner_authorization')
    with pytest.raises(ValueError):validate_plan(plan,{'rows':rows})


def test_pause_polish_removes_only_long_quiet_gap():
    from pydub import AudioSegment
    from targeted_episode_repair import polish_measured_pauses
    tone=Sine(440).to_audio_segment(duration=1000)
    source=tone+AudioSegment.silent(duration=800)+tone+tone
    rows=[dict(kind='speech',speaker='ALEX',text='target',segment=1,start=0,end=2.8),dict(kind='speech',speaker='JAMIE',text='later',segment=1,start=2.8,end=3.8)]
    result,timeline,events=polish_measured_pauses(source,{'rows':rows},{'pause_polish_texts':['target']})
    assert events[0]['removed_seconds']==.55
    assert len(result)==3250
    assert result[:1000].raw_data==source[:1000].raw_data
    assert result[1250:].raw_data==source[1800:].raw_data
    assert timeline['rows'][1]['start']==2.25
