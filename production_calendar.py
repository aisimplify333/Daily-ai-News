"""Owner-directed episode exclusions, checked before any paid work."""
import json
from pathlib import Path


def skip_reason(date, path='production_calendar.json'):
    config = Path(path)
    if not config.exists():
        return ''
    return json.loads(config.read_text()).get('skipped_dates', {}).get(date, '')


def assert_production_allowed(date):
    reason = skip_reason(date)
    if reason:
        raise RuntimeError(f'Episode {date} intentionally skipped: {reason}')
