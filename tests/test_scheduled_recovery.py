from scheduled_recovery import checkpoint


def test_prefers_exact_pre_tts_checkpoint_and_protects_paid_master(tmp_path):
    date='2026-12-10'
    for name in ('grounded_story_slate.json','story_slate_decision.json',
                 f'script_pre_tts_{date}.txt', f'script_length_checkpoint_{date}.txt',
                 f'script_fact_candidate_{date}.txt'):
        (tmp_path/name).write_text('saved')
    assert checkpoint(tmp_path,date)==f'script_pre_tts_{date}.txt'
    (tmp_path/f'podcast_{date}.mp3').write_bytes(b'paid-master')
    assert checkpoint(tmp_path,date)=='completed_master'
    assert checkpoint(tmp_path,'2026-12-11') is None


def test_prefers_full_length_checkpoint_over_earlier_fact_candidate(tmp_path):
    date='2026-12-16'
    for name in ('grounded_story_slate.json','story_slate_decision.json',
                 f'script_length_checkpoint_{date}.txt',
                 f'script_fact_candidate_{date}.txt'):
        (tmp_path/name).write_text('saved')
    assert checkpoint(tmp_path,date)==f'script_length_checkpoint_{date}.txt'
