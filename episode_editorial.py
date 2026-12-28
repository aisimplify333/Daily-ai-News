"""Date-scoped creative direction; source claims remain in verified research."""
import json
from pathlib import Path


def dated_direction(date, key, path='editor_discovery.json'):
    # The owner-approved special is isolated from the rolling discovery file.
    if date in ('2026-12-25', '2026-12-29', '2026-12-30', '2026-12-31') and path == 'editor_discovery.json':
        path = Path(__file__).parent / 'producer_desk' / f'{date}-creative-direction.json'
    try:
        brief = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return ''
    if not isinstance(brief, dict) or brief.get('episode_date') != date:
        return ''
    direction = brief.get(key, '')
    return ('EPISODE PRODUCER DIRECTION (creative guidance, not factual evidence):\n'
            + direction[:8000]) if isinstance(direction, str) and direction else ''


def writer_direction(date, path='editor_discovery.json'):
    return dated_direction(date, 'writer_direction', path)
