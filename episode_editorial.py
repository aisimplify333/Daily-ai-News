"""Date-scoped creative direction; source claims remain in verified research."""
import json
from pathlib import Path


def writer_direction(date, path='editor_discovery.json'):
    try:
        brief = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return ''
    if brief.get('episode_date') != date:
        return ''
    direction = brief.get('writer_direction', '')
    return ('EPISODE PRODUCER DIRECTION (creative guidance, not factual evidence):\n'
            + direction[:8000]) if isinstance(direction, str) and direction else ''
