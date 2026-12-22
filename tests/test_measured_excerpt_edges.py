from unittest.mock import patch
from production_assets import choose_clip


def test_excerpt_needs_a_complete_reply_and_clean_edges():
    turns = [
        dict(kind='speech', segment=2, speaker=name, start=i*8, end=(i+1)*8, text=line)
        for i, (name, line) in enumerate([
            ('ALEX', 'Is it worth paying double?'),
            ('JAMIE', 'Time the person who checks it.'),
            ('RUFUS', 'They tend to charge by the hour.'),
        ])
    ]
    timeline = {'rows': turns}
    with patch('writer_room_v3_1._find_shareable_exchange',
               return_value={'passed': True, 'score': 6, 'turns': turns}):
        assert choose_clip(timeline)['seconds'] == 24
        for end in ('access changes —', 'Does it?', 'If it works…', 'a reason,”'):
            assert choose_clip({'rows': turns[:2] + [dict(turns[-1], text=end)]}) is None
        before = dict(turns[0], segment=1, start=-1, end=0.16)
        after = dict(turns[-1], segment=3, start=23.84, end=25)
        assert choose_clip({'rows': [before] + turns}) is None
        assert choose_clip({'rows': turns + [after]}) is None
