"""Keep optional creative outages from losing a complete sourced core episode."""
import json
import re
from pathlib import Path


def restore_spoken_boundaries(script):
    if re.search(r'^###\s*SEGMENT\s+\d', script or '', re.M | re.I):
        return script
    lines = (script or '').splitlines()
    patterns = [r"^ALEX: (?:Okay, let's start with the plain version\.|Our first story\.)",
                r'^ALEX: Our second story[.,]', r'^ALEX: Our third story[.,]',
                r'^ALEX: So, the question we started with\.']
    anchors = [[i for i,l in enumerate(lines) if re.search(p,l)] for p in patterns]
    if not all(len(a) == 1 for a in anchors):
        return script
    indices = [a[0] for a in anchors]
    if indices != sorted(set(indices)) or indices[0] == 0:
        return script
    # Formatting-only recovery: all spoken words remain exactly in order.
    for number, index in reversed(list(enumerate(indices, 2))):
        lines.insert(index, f'### SEGMENT {number}')
    return '### SEGMENT 1\n' + '\n'.join(lines)


def optional_feature(script, date, research, add):
    report = {'date': date, 'blocking': False}
    from jamie_transformation import status
    if status(script)['pass']:
        report['status'] = 'included_recovered'
        Path('optional_feature_report.json').write_text(json.dumps(report, indent=2) + '\n')
        return script, None
    try:
        case = research()
        candidate = add(script, case)
        from jamie_transformation import status
        if not status(candidate)['pass']:
            raise ValueError('incomplete_feature')
        report['status'] = 'included'
        result = candidate, case
    except Exception as exc:
        report.update(status='omitted_core_preserved', error_type=type(exc).__name__)
        result = script, None
    Path('optional_feature_report.json').write_text(json.dumps(report, indent=2) + '\n')
    if date >= '2026-12-11' and result[1] is None:
        Path(f'script_feature_blocked_{date}.txt').write_text(script)
        raise RuntimeError("Jamie feature is mandatory; core preserved for targeted recovery")
    return result


def feature_ready_for_render(script, date, report_path="optional_feature_report.json"):
    """Require a complete feature or an explicit same-day approved omission."""
    from jamie_transformation import status
    if status(script)['pass']:
        return True
    if date >= '2026-12-11':
        raise RuntimeError("Jamie feature is mandatory; omission is no longer permitted")
    try:
        report = json.loads(Path(report_path).read_text())
    except (OSError, ValueError):
        report = {}
    if (report.get('date') == date
            and report.get('status') == 'omitted_core_preserved'
            and report.get('blocking') is False):
        return False
    raise RuntimeError("Final render script is missing Jamie's complete transformation")
