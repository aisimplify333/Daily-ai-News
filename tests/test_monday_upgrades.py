import copy
import hashlib
import json
from pathlib import Path

import pytest
from pydub import AudioSegment
from pydub.generators import Sine

from conversation_overlap import eligible, mix_pair, prepare_overlaps
from production_assets import build_timeline
from upgrade_acceptance import CATEGORIES, require_review


def turn(speaker, text, index):
    return dict(kind='speech', speaker=speaker, text=text, segment=2,
                start_index=index, end_index=index+1)


def test_two_distinct_signals_really_overlap_without_losing_spoken_samples():
    left = Sine(440).to_audio_segment(duration=1000).apply_gain(-16)
    right = Sine(880).to_audio_segment(duration=1000).apply_gain(-16)
    result, end, start, evidence = mix_pair(left, right)
    assert (len(result), end, start) == (1840, 1000, 840)
    a, b = left.set_channels(2), right.set_channels(2)
    assert result[:840].raw_data == a[:840].raw_data
    assert result[1000:].raw_data == b[160:].raw_data
    assert result[840:1000].raw_data == (a[-160:]-3).overlay(b[:160]-3).raw_data
    assert evidence['milliseconds'] == 160


def test_silent_edges_do_not_masquerade_as_voice_overlap():
    tone = Sine(440).to_audio_segment(duration=1000).apply_gain(-16)
    result, end, start, evidence = mix_pair(tone + AudioSegment.silent(100), AudioSegment.silent(100) + tone)
    assert evidence['left_silence_trim_ms'] >= 95
    assert evidence['right_silence_trim_ms'] >= 95
    assert end-start == 160
    assert mix_pair(tone + AudioSegment.silent(800), tone) is None


@pytest.mark.parametrize('text', ['The price is 45 dollars—', 'That is not proven—',
    'The Ledger brings you—', 'According to the testimony—', 'The victim was speaking—'])
def test_factual_qualifiers_sponsors_and_harm_are_not_overlapped(text):
    assert not eligible(turn('ALEX', text, 0), turn('JAMIE', 'Hold that thought.', 1))


def test_real_mix_and_timeline_keep_following_audio_aligned(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    files = []
    for i in range(3):
        path = tmp_path / f'{i}.wav'
        Sine(440+i*220).to_audio_segment(duration=1000).apply_gain(-16).export(path, format='wav')
        files.append(path)
    hashes = [hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
    markers = [turn('ALEX', 'That sounds wonderfully simple—', 0),
               turn('JAMIE', 'Until you try it.', 1), turn('RUFUS', 'Now explain the mechanism.', 2)]
    output, remapped, report = prepare_overlaps(files, markers, tmp_path, '2026-12-14')
    duration = sum(len(AudioSegment.from_file(p))/1000 for p in output)
    timeline = build_timeline(output, remapped, duration)
    a,b,c = timeline['rows']
    assert report['count'] == 1
    assert a['start'] == 0 and a['end'] == pytest.approx(1, abs=.01)
    assert b['start'] == pytest.approx(.84, abs=.01)
    assert b['end'] == c['start'] == pytest.approx(1.84, abs=.01)
    assert c['end'] == pytest.approx(2.84, abs=.01)
    assert hashes == [hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
    assert 'overlap_mix' not in markers[0]


def acceptable_review():
    evidence = [{'seconds':1, 'spoken_anchor':'A reason is a key',
                 'audible_observation':'The voice rises sharply on reason then relaxes into the final phrase.'},
                {'seconds':8, 'spoken_anchor':'Let me explain that',
                 'audible_observation':'A quieter lower register contrasts with the earlier quick incredulous response.'}]
    report = {'complete':True, 'audio_sha256':'sha', 'duration_seconds':1400,
              'clips':[{'start_seconds':0, 'end_seconds':1400, 'defects':[],
                        'upgrade_ratings':{k:{'score':9, 'evidence':copy.deepcopy(evidence)} for k in CATEGORIES}}]}
    report['editorial_assessment'] = {k:{'score':9, 'evidence':[
        dict(script_anchor='A specific announcement', observation='The reported development supports a specific question with documented consequences.'),
        dict(script_anchor='A useful example', observation='The practical case provides a concrete test and acknowledges its limitations.')
    ]} for k in ('story_strength','structure','practical_value')}
    rows=[]
    for i in range(3):
        rows += [dict(kind='speech', start=i*10, end=i*10+2, overlap_mix=str(i)),
                 dict(kind='speech', start=i*10+1.84, end=i*10+4, overlap_mix=str(i))]
    return report, dict(duration_seconds=1400, rows=rows)


def test_release_requires_current_audio_specific_evidence_and_real_overlaps():
    report,timeline = acceptable_review()
    assert require_review(report, 'sha', timeline)['pass']
    with pytest.raises(RuntimeError, match='encoded master'):
        require_review(report, 'different-master', timeline)
    report['clips'][0]['upgrade_ratings']['jamie_range']['score'] = 8
    report['editorial_assessment']['structure']['score'] = 7
    decision = require_review(report, 'sha', timeline)
    assert decision['pass'] and decision['scores_advisory'] and not decision['creative_target_met']
    assert decision['minimum_section_scores']['jamie_range'] == 8
    assert decision['editorial_scores']['structure'] == 7
    report['clips'][0]['defects'] = [{'description':'clipped speech'}]
    with pytest.raises(RuntimeError, match='defects'):
        require_review(report, 'sha', timeline)
    report,timeline = acceptable_review()
    timeline['rows'][1]['start'] = 2
    with pytest.raises(RuntimeError, match='overlaps'):
        require_review(report, 'sha', timeline)
    report,timeline = acceptable_review()
    report['clips'][0]['upgrade_ratings']['rufus_range']['evidence'] = []
    with pytest.raises(ValueError, match='examples'):
        require_review(report, 'sha', timeline)


def test_generic_old_perfect_review_cannot_pass():
    report,timeline = acceptable_review()
    report['clips'][0].pop('upgrade_ratings')
    report['clips'][0]['scores'] = dict(natural_delivery=5, cast_connection=5)
    with pytest.raises(ValueError, match='upgrade ratings'):
        require_review(report, 'sha', timeline)


def test_monday_rejects_thin_roundups_and_requires_concrete_story_case():
    import datetime as dt
    from grounded_news_v1 import _normalize_story
    now = dt.datetime(2026, 12, 14, 10, tzinfo=dt.timezone.utc)
    raw = dict(headline='Company announces a specific new release', publisher='Reuters',
        published_at=now.isoformat(), source_url='https://www.reuters.com/technology/specific-event/',
        summary='A detailed synthetic test summary. ' * 5,
        facts=['Event happened.', 'Access is limited.', 'Timing is explicit.', 'Prior state differs.'],
        original_publication_verified=True,
        editorial_case=dict(new_development='New release', affected_listener='Developers',
                            distinct_question='Who can use it?', practical_payoff='Check eligibility.'))
    assert _normalize_story(raw, now)
    assert _normalize_story(dict(raw, headline='Weekly roundup of company posts'), now) is None
    assert _normalize_story(dict(raw, facts=raw['facts'][:2]), now) is None
    assert _normalize_story(dict(raw, editorial_case={}), now) is None


def test_context_survives_split_turn_without_repeating_nonverbal_reaction(tmp_path):
    from performance_plan import performance_note
    path = tmp_path/'plan.json'
    text = 'This is the opening of a response. Here is the second part with more detail.'
    path.write_text(json.dumps({'directions':[dict(speaker='JAMIE',text=text,
        reaction='huff', previous='RUFUS: That is quite a promise.')]}))
    assert 'huff' in performance_note('This is the opening of a response.', 'JAMIE', path)
    note = performance_note('Here is the second part with more detail.', 'JAMIE', path)
    assert 'That is quite a promise.' in note and 'huff' not in note


def test_duplicate_welcome_is_cleaned_without_removing_closing_brand():
    from listener_quality import clean
    text = "ALEX: Welcome to The AI Edge. I'm Alex, here with Jamie and Rufus, and this is The AI Edge. Today we discuss chips.\nALEX: That's The AI Edge."
    result = clean(text)
    assert result.count('The AI Edge') == 2
    assert 'Today we discuss chips.' in result
