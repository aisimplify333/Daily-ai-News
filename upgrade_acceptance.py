"""Monday's explicit release contract. Model judgments are not human approval."""
import hashlib
import json
from pathlib import Path

EFFECTIVE_DATE = '2026-12-14'
CATEGORIES = ('clarity', 'cast_connection', 'jamie_range', 'rufus_range', 'pacing')
EDITORIAL_CATEGORIES = ('story_strength', 'structure', 'practical_value')


def validate_editorial(payload):
    if not isinstance(payload, dict):
        raise ValueError('Missing separate editorial assessment')
    for category in EDITORIAL_CATEGORIES:
        row = payload.get(category)
        if (not isinstance(row, dict) or type(row.get('score')) not in (int, float)
            or not 0 <= row['score'] <= 10 or len(row.get('evidence', [])) < 2):
            raise ValueError('Missing concrete editorial score: ' + category)
        for item in row['evidence']:
            if (not isinstance(item, dict) or not item.get('script_anchor')
                or len(str(item.get('observation', '')).split()) < 8):
                raise ValueError('Editorial rating needs specific script evidence')
    return payload


def validate_upgrade_clip(payload, duration):
    ratings = payload.get('upgrade_ratings')
    if not isinstance(ratings, dict):
        raise ValueError('Missing audible upgrade ratings')
    for category in CATEGORIES:
        row = ratings.get(category)
        if row is None and category in ('jamie_range', 'rufus_range'):
            continue  # No voice identification/coverage means no invented rating.
        if not isinstance(row, dict) or type(row.get('score')) not in (int, float) or not 0 <= row['score'] <= 10:
            raise ValueError('Missing upgrade rating: ' + category)
        evidence = row.get('evidence', [])
        if len(evidence) < 2:
            raise ValueError('Need two concrete audible examples: ' + category)
        for index, item in enumerate(evidence):
            label = category + '.evidence[' + str(index) + ']'
            if not isinstance(item, dict):
                raise ValueError(label + ' must be an object')
            if type(item.get('seconds')) not in (int, float) or not 0 <= item['seconds'] <= duration:
                raise ValueError(label + '.seconds must be clip-relative, between 0 and ' + str(duration))
            words = len(str(item.get('spoken_anchor', '')).split())
            if not 3 <= words <= 20:
                raise ValueError(label + '.spoken_anchor needs 3-20 words; received ' + str(words))
            if len(str(item.get('audible_observation', '')).split()) < 8:
                raise ValueError(label + '.audible_observation needs at least 8 words of audible evidence')
    return payload


def require_review(report, sha, timeline):
    if not report.get('complete') or report.get('audio_sha256') != sha:
        raise RuntimeError('Current encoded master needs a complete audio review')
    duration = report.get('duration_seconds', 0)
    if duration <= 1320 or abs(timeline.get('duration_seconds', 0)-duration) > 1:
        raise RuntimeError('Master must exceed 22 minutes with matching timeline')
    editorial = validate_editorial(report.get('editorial_assessment'))
    if any(editorial[k]['score'] < 9 for k in EDITORIAL_CATEGORIES):
        raise RuntimeError('Editorial 9/10 minimum not met; repair the specific story/structure/usefulness gap')
    clips = report.get('clips', [])
    covered = 0
    scores = {category: [] for category in CATEGORIES}
    for clip in clips:
        start, end = clip.get('start_seconds', -1), clip.get('end_seconds', -1)
        if start < 0 or start > covered + .1 or end <= start or end > duration + .1:
            raise RuntimeError('Audio review has a coverage gap')
        covered = max(covered, end)
        validate_upgrade_clip(clip, end-start)
        if report.get('evidence_contract') == 'measured-speaker-anchors-v1':
            from review_evidence import validate_timeline_evidence
            validate_timeline_evidence(clip,timeline)
        if clip.get('defects'):
            raise RuntimeError('Audible defects require targeted inspection/repair')
        for category in CATEGORIES:
            row = clip['upgrade_ratings'].get(category)
            if row is not None:
                scores[category].append(row['score'])
    if covered < duration - .1:
        raise RuntimeError('Audio review does not cover the ending')
    # An excellent intro cannot conceal a weak feature or closing exchange.
    if any(not values or min(values) < 9 for values in scores.values()):
        raise RuntimeError('9/10 minimum not met in every assessed audio section; repair the identified sections')
    rows = [r for r in timeline.get('rows', []) if r.get('kind') == 'speech']
    overlaps = [(a, b) for a, b in zip(rows, rows[1:]) if b['start'] < a['end']-.08]
    if not 3 <= len(overlaps) <= 6 or any(not a.get('overlap_mix') or a.get('overlap_mix') != b.get('overlap_mix') for a,b in overlaps):
        raise RuntimeError('Need 3–6 measured selective voice overlaps, not zero-gap handoffs')
    return {'pass': True, 'minimum_section_scores': {k:min(v) for k,v in scores.items()},
            'overlaps': len(overlaps), 'basis': 'automated evidence-based audio assessment; not human approval'}


def require_saved_review(audio_path, date):
    if date < EFFECTIVE_DATE:
        return
    from production_calendar import assert_production_allowed
    assert_production_allowed(date)
    path = Path(audio_path)
    report = json.loads(path.with_suffix('.upgrade-review.json').read_text())
    timeline = json.loads(path.with_suffix('.timeline.json').read_text())
    return require_review(report, hashlib.sha256(path.read_bytes()).hexdigest(), timeline)
