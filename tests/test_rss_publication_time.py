"""Exercise the feed date formatter without importing paid production clients."""
import ast
import datetime as dt
from pathlib import Path
from types import SimpleNamespace
from email.utils import parsedate_to_datetime
import pytest


def formatter(now):
    tree = ast.parse((Path(__file__).parents[1] / 'main.py').read_text())
    feed = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'update_feed_xml')
    function = next(n for n in feed.body if isinstance(n, ast.FunctionDef) and n.name == 'rfc2822_from_date')
    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz) if tz else now.replace(tzinfo=None)
    namespace = {'datetime': SimpleNamespace(datetime=Clock, timezone=dt.timezone)}
    exec(compile(ast.Module(body=[function], type_ignores=[]), '<feed-date>', 'exec'), namespace)
    return namespace['rfc2822_from_date']


@pytest.mark.parametrize('instant,date', [
    ('2026-12-14T09:00:00+00:00', '2026-12-14'),
    ('2026-07-13T09:00:00+00:00', '2026-07-13'),
    ('2026-12-15T01:00:00+00:00', '2026-12-14'),
])
def test_current_eastern_edition_is_not_future_dated(instant, date):
    now = dt.datetime.fromisoformat(instant)
    assert parsedate_to_datetime(formatter(now)(date)).replace(tzinfo=dt.timezone.utc) == now


def test_historical_fallback_date_is_preserved():
    now = dt.datetime(2026, 12, 14, 9, tzinfo=dt.timezone.utc)
    assert formatter(now)('2026-12-11') == 'Fri, 11 Dec 2026 12:00:00 -0000'
