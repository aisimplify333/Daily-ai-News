"""Apply producer corrections before previously aired claims become callbacks."""
import json
from pathlib import Path


def apply_corrections(episodes, memory_path):
    path = Path(memory_path).parent / 'continuity_corrections.json'
    if not path.exists():
        return episodes
    corrections = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(corrections, dict):
        raise ValueError('Continuity corrections must be keyed by episode date')
    result = []
    for episode in episodes:
        if not isinstance(episode, dict):
            result.append(episode)
            continue
        patch = corrections.get(episode.get('date'))
        if patch is None:
            result.append(episode)
            continue
        if not isinstance(patch, dict) or 'date' in patch:
            raise ValueError('A continuity correction cannot change episode identity')
        result.append({**episode, **patch})
    return result
