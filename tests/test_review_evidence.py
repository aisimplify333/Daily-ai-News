import pytest
from review_evidence import validate_timeline_evidence
from review_rendered_episode import editorial_response_schema

def test_rejects_wrong_voice_and_generic_evidence():
    rows=[dict(kind='speech',speaker='ALEX',text='Welcome Jamie and Rufus to our show',start=20,end=25),dict(kind='speech',speaker='JAMIE',text='The deadline changed from Tuesday to Wednesday',start=30,end=35)]
    clip=dict(start_seconds=0,end_seconds=120,upgrade_ratings={'jamie_range':{'score':9,'evidence':[{'seconds':21,'spoken_anchor':'Welcome Jamie and Rufus','audible_observation':'On Welcome the voice rises and then falls with a warm ending.'}]}})
    with pytest.raises(ValueError,match='speaker timeline'):validate_timeline_evidence(clip,{'rows':rows})
    e=clip['upgrade_ratings']['jamie_range']['evidence'][0]
    e.update(seconds=31,spoken_anchor='deadline changed from Tuesday to Wednesday',audible_observation='The stress shifts from Tuesday toward Wednesday, with a firm lower ending.')
    assert validate_timeline_evidence(clip,{'rows':rows}) is clip
    e['audible_observation']='The speaker is professional and natural with a very smooth and engaging cadence.'
    with pytest.raises(ValueError,match='generic praise'):validate_timeline_evidence(clip,{'rows':rows})

def test_editorial_schema_requires_separate_categories_without_inflating_scores():
    s=editorial_response_schema()
    assert s['type']=='object'
    assert set(s['required'])=={'story_strength','structure','practical_value'}
    assert s['properties']['story_strength']['properties']['score']['minimum']==0


def test_alignment_preserves_low_rating_and_only_uses_unique_spoken_turns():
    from independent_audio_review import align_evidence
    from upgrade_acceptance import CATEGORIES
    rows = [dict(kind='speech', speaker='RUFUS', start=81.475, end=86.039,
                 text='And this is the man who runs one of the labs'),
            dict(kind='speech', speaker='JAMIE', start=90, end=99,
                 text='The deadline changed from Tuesday to Wednesday')]
    def result():
        ratings = {key: dict(score=6, evidence=[
            dict(seconds=12.8, spoken_anchor='the man who runs one of the labs',
                 audible_observation='Rufus drops his pitch on labs immediately after a brief hesitation.'),
            dict(seconds=88, spoken_anchor='The deadline changed from Tuesday',
                 audible_observation='Jamie stresses Tuesday and pauses before naming the corrected day.')])
            for key in CATEGORIES}
        ratings.update(jamie_range=None,rufus_range=None)
        return dict(upgrade_ratings=ratings)
    clip = align_evidence(result(), {'rows':rows}, 10, 105)
    rating = clip['upgrade_ratings']['clarity']
    entry = rating['evidence'][0]
    assert rating['score']==6 and entry['model_estimate_seconds']==12.8
    assert entry['seconds']==pytest.approx(71.475) and entry['measured_speaker']=='RUFUS'
    with pytest.raises(ValueError, match='uniquely'):
        align_evidence(result(), {'rows':rows+[dict(rows[0],start=100,end=103)]},10,105)
