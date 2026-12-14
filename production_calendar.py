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
    hold_path = Path('producer_desk/recovery_edits') / f'{date}-hold.json'
    if hold_path.exists():
        hold = json.loads(hold_path.read_text())
        if hold.get('date') != date:
            raise RuntimeError('Invalid dated production hold')
        if hold.get('production_blocked') is True:
            raise RuntimeError(f'Episode {date} held: ' + hold['reason'])
