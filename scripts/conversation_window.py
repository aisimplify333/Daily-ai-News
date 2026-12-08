"""Review the latest ten saved transcripts; no invented retention or ratings."""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from conversation_craft import diagnose
from listener_editorial import editorial_diagnostics


def build(root, limit=10):
    records = []
    for path in sorted((root / 'episode_audio').glob('podcast_????-??-??.txt'), reverse=True)[:limit]:
        date = path.stem.removeprefix('podcast_')
        text = path.read_text(encoding='utf-8')
        normalized = re.sub(r'(?m)^SEGMENT ([1-5])\b', r'### SEGMENT \1', text)
        report = editorial_diagnostics(normalized)
        records.append({'date': date, 'transcript': path.as_posix(),
                        'diagnostics': report, 'craft': diagnose(text)})
    return {'basis': 'saved transcript review, not audio or audience measurement',
            'blocking': False, 'window_size': len(records), 'episodes': records,
            'audience_metrics': None,
            'measurement_needed': ['opening retention', 'episode completion',
                                   'returning listeners', 'clip-to-episode visits'],
            'interpretation': 'Compare like-for-like platform exports and observation windows. '
                              'Small samples are directional; these transcript flags do not prove growth.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path('.'))
    parser.add_argument('--output', type=Path, default=Path('conversation_window_report.json'))
    args = parser.parse_args()
    result = build(args.root)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'episodes_reviewed': result['window_size'], 'blocking': False}))
