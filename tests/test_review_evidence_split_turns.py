import pytest

from independent_audio_review import align_evidence


def _rating(anchor):
    return {
        'score': 6,
        'evidence': [
            {
                'seconds': 94.0,
                'spoken_anchor': anchor,
                'audible_observation': 'Jamie changes pitch on folder while quoting a quick correction to the agent.',
            },
            {
                'seconds': 104.0,
                'spoken_anchor': "That's OpenAI's number not an independent test",
                'audible_observation': 'Jamie flattens independent into a firmer analytical register after the playful quotation.',
            },
        ],
    }


def _result(anchor):
    ratings = {name: _rating(anchor) for name in ('clarity', 'cast_connection', 'pacing')}
    ratings['jamie_range'] = _rating(anchor)
    ratings['rufus_range'] = None
    return {'upgrade_ratings': ratings, 'defects': []}


def test_named_voice_anchor_may_span_adjacent_same_speaker_rows():
    timeline = {'rows': [
        {'kind': 'speech', 'speaker': 'JAMIE', 'start': 78.0, 'end': 96.1,
         'text': 'You can redirect it mid-task. No, not that folder —'},
        {'kind': 'speech', 'speaker': 'JAMIE', 'start': 96.2, 'end': 97.1,
         'text': 'the other one.'},
        {'kind': 'speech', 'speaker': 'ALEX', 'start': 97.2, 'end': 98.3,
         'text': 'And the speed claim?'},
        {'kind': 'speech', 'speaker': 'JAMIE', 'start': 98.4, 'end': 113.2,
         'text': "That's OpenAI's number, not an independent test."},
    ]}
    aligned = align_evidence(_result('No not that folder the other one'), timeline, 0, 120)
    row = aligned['upgrade_ratings']['jamie_range']['evidence'][0]
    assert row['measured_speaker'] == 'JAMIE'
    assert row['seconds'] == 78.0


def test_named_voice_anchor_cannot_span_a_different_speaker():
    timeline = {'rows': [
        {'kind': 'speech', 'speaker': 'JAMIE', 'start': 10.0, 'end': 11.0, 'text': 'No not that'},
        {'kind': 'speech', 'speaker': 'ALEX', 'start': 11.1, 'end': 12.0, 'text': 'folder the other one'},
        {'kind': 'speech', 'speaker': 'JAMIE', 'start': 20.0, 'end': 21.0,
         'text': "That's OpenAI's number, not an independent test."},
    ]}
    with pytest.raises(ValueError, match='uniquely match'):
        align_evidence(_result('No not that folder the other one'), timeline, 0, 120)
