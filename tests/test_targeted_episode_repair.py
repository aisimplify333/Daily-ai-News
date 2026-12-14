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
