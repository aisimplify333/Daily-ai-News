import pytest
from retrospective_slate import load_slate, is_approved_slate, write_report
from episode_freshness import assert_fresh_episode

@pytest.mark.parametrize("date", ["2026-12-29", "2026-12-30", "2026-12-31"])
def test_date_bound_retrospective(date, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    stories = load_slate(date)
    assert len(stories) == 3
    assert is_approved_slate(stories, date)
    assert all(s["published_at"] < date and len(s["facts"]) >= 4 for s in stories)
    write_report(stories, date)
    assert (tmp_path / "grounded_research_report.json").is_file()
    assert_fresh_episode(stories, date, "Unique historical title", root=tmp_path)
    stories[0]["facts"] = ["invented"]
    assert not is_approved_slate(stories, date)
    with pytest.raises(ValueError):
        write_report(stories, date)
    with pytest.raises(ValueError):
        assert_fresh_episode(stories, date, root=tmp_path)

def test_ordinary_date_has_no_exception():
    assert load_slate("2027-01-01") is None
    assert not is_approved_slate([], "2027-01-01")
