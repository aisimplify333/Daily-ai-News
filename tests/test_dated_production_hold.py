import json
from pathlib import Path
import pytest
from production_calendar import assert_production_allowed
from upgrade_acceptance import require_saved_review


def test_exhausted_date_blocks_production_and_publication_only_for_that_date(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = Path('producer_desk/recovery_edits'); folder.mkdir(parents=True)
    (folder/'2026-12-14-hold.json').write_text(json.dumps(dict(date='2026-12-14',
        production_blocked=True, reason='Two targeted repair cycles exhausted; preserve master.')))
    with pytest.raises(RuntimeError, match='Two targeted repair cycles exhausted'):
        assert_production_allowed('2026-12-14')
    with pytest.raises(RuntimeError, match='held'):
        require_saved_review(Path('unpublished.mp3'), '2026-12-14')
    assert_production_allowed('2026-12-15')
    require_saved_review(Path('historical.mp3'), '2026-12-11')


def test_owner_skip_remains_distinct_from_quality_hold(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path('production_calendar.json').write_text(json.dumps({'skipped_dates':{'2026-12-10':'Never backfill'}}))
    with pytest.raises(RuntimeError, match='intentionally skipped'):
        assert_production_allowed('2026-12-10')
    assert_production_allowed('2026-12-14')
