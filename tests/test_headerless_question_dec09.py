from writer_room_v3_1 import _ensure_connection_elements


def test_headerless_canonical_question_is_idempotent():
    q = 'ALEX: Today’s question for you: What changes next?'
    script = 'ALEX: Keep this substantive discussion.\n' + '\n'.join([q] * 6)
    board = {'listener_question': 'What changes next?'}
    result = _ensure_connection_elements(script, [], board, '2026-12-09')
    assert result.count('Today’s question for you:') == 1
    assert 'Keep this substantive discussion.' in result
    assert _ensure_connection_elements(result, [], board, '2026-12-09') == result
