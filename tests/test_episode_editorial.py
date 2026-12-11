import json
from pathlib import Path
from unittest.mock import patch
import pytest
from episode_editorial import writer_direction
from production_calendar import assert_production_allowed, skip_reason


def test_skip_is_date_scoped_and_blocks_runner(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path('production_calendar.json').write_text(json.dumps({'skipped_dates': {'2026-12-10': 'owner request'}}))
    with pytest.raises(RuntimeError, match='intentionally skipped'):
        assert_production_allowed('2026-12-10')
    assert_production_allowed('2026-12-11')
    assert skip_reason('2026-12-11') == ''


def test_brief_reaches_writer_only_on_target_date(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path('editor_discovery.json').write_text(json.dumps({'episode_date': '2026-12-11', 'writer_direction': 'Reclaim the interrupted thought.'}))
    import writer_room_v3_1 as writer
    with patch.object(writer, '_hard_title', return_value='Title'):
        prompt = writer._writer_prompt([], [], '2026-12-11', {}, {})
        stale = writer._writer_prompt([], [], '2026-12-14', {}, {})
    assert 'Reclaim the interrupted thought.' in prompt
    assert 'Reclaim the interrupted thought.' not in stale
    assert writer_direction('2026-12-10') == ''
