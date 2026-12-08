"""Regressions from December 7; protect substantive speech and recovery paths."""
from conversation_craft import diagnose
from editorial_contract import audit, feature_status
from listener_editorial import editorial_diagnostics
from writer_room_v3_1 import _ensure_connection_elements, _writer_prompt


def test_monday_close_has_one_question_credit_and_cta_and_keeps_analysis():
    script = '''### SEGMENT 5 — Closing
ALEX: The policy is still a proposal.
RUFUS: This episode was also brought to you by The Ledger, practical AI signal.
ALEX: Your turn: would you want oversight or a shared standard first?
ALEX: Today's question for you: What would change your mind about the proposal?
RUFUS: A quick final note: today’s episode was brought to you by The Ledger—decision-grade AI signal.
ALEX: The Ledger covered the proposal; the underlying question remains open.
ALEX: Follow The AI Edge now. Join us next episode for what changes next.
'''
    board = {'listener_question': 'What would change your mind about the proposal?'}
    result = _ensure_connection_elements(script, [], board, '2026-12-07')
    assert result.count('brought to you by The Ledger') == 1
    assert result.count('question for you:') == 1
    assert 'Your turn:' not in result
    assert 'The policy is still a proposal.' in result
    assert 'The Ledger covered the proposal;' in result
    assert result.count('Follow The AI Edge now.') == 1
    assert _ensure_connection_elements(result, [], board, '2026-12-07') == result


def test_longer_lead_is_advisory_and_not_an_imbalance_by_itself():
    script = '\n'.join(f'### SEGMENT {seg}\nJAMIE: ' + ' '.join(f'w{seg}_{n}' for n in range(words))
                       for seg, words in [(2, 550), (3, 250), (4, 200)])
    report = editorial_diagnostics(script)
    assert not report['blocking']
    assert not any('dominance' in flag for flag in report['flags'])


def test_desk_requires_response_but_not_invented_scenery():
    script = '''### SEGMENT 3
ALEX: Rufus, take us to the global desk.
RUFUS: The companies propose a shared data format.
JAMIE: Does the announcement establish that it works already?
RUFUS: No. It describes the goal; adoption remains uncertain.
ALEX: Back to the wider story.
'''
    assert feature_status(script)['present']
    assert not any('sourced on-location scene' in issue for issue in audit(script)['issues'])


def test_diagnostics_locate_monday_defects_without_rewriting_facts():
    script = "JAMIE: I'll add a small joke.\nALEX: I'll keep us out of a big theory.\nJAMIE: The guide was updated July 1st; I rechecked it on December 7th."
    report = diagnose(script)
    assert [row['line'] for row in report['findings']] == [1, 2, 3]
    assert not report['blocking'] and report['quality_score'] is None
    assert diagnose('JAMIE: The source calls it a joke.')['findings'] == []


def test_all_writers_receive_desk_and_depth_policy():
    prompt = _writer_prompt([], [], '2026-12-08', {}, {})
    assert '50/28/22' in prompt
    assert 'There is no hard runtime ceiling' in prompt
    assert 'CONVERSATION UPGRADE' in prompt
    assert 'No imaginary foyer' in prompt
    assert '33-minute total ceiling' not in prompt


def test_recent_window_uses_dated_transcripts_and_reports_unknown_metrics(tmp_path):
    from scripts.conversation_window import build
    folder = tmp_path / 'episode_audio'
    folder.mkdir()
    for day in range(1, 13):
        (folder / f'podcast_2026-11-{day:02d}.txt').write_text('SEGMENT 2 — Story\nJAMIE: A concrete discovery.')
    result = build(tmp_path)
    assert result['window_size'] == 10
    assert result['episodes'][0]['date'] == '2026-11-12'
    assert result['episodes'][-1]['date'] == '2026-11-03'
    assert result['audience_metrics'] is None
    assert not result['blocking']
    assert result['episodes'][0]['diagnostics']['story_words'][2] == 3


def test_audition_keeps_production_voices_and_no_news_or_publish_path():
    from auditions.conversation_upgrade import VOICES, SCENE
    assert VOICES == {'ALEX': 'Charon', 'JAMIE': 'Sulafat', 'RUFUS': 'Iapetus'}
    assert len(SCENE) == 14
    assert 'Imagine' in SCENE[0][2]
