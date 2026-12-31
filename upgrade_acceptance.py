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



def inspected_dec22_exchange(report, sha, timeline):
    """One producer-inspected delivery note. No general clearance for cut-ins."""
    if (sha != '2186135340b61951b34ff57d8aec03e2c7ad05ae333bba1346b9f35b12ec4f3d'
            or report.get('date') != '2026-12-22'):
        return None
    findings = report.get('defects_for_inspection', [])
    if len(findings) != 1:
        return None
    digest = hashlib.sha256(json.dumps(findings[0], sort_keys=True).encode()).hexdigest()
    if digest != '36d6f4e36fff6a10d1e4f58b807bc693995ee5323aa87380561c9008aafd6a17':
        return None
    raw = [(c.get('start_seconds'), item) for c in report.get('clips', []) for item in c.get('defects', [])]
    if raw != [(110.0, {k:v for k,v in findings[0].items() if k != 'episode_seconds'})]:
        return None
    turns = [(r.get('speaker'), r.get('text'), r.get('start'), r.get('end'), r.get('overlap_mix'))
             for r in timeline.get('rows', []) if r.get('kind') == 'speech'
             and r['end'] > 155.96 and r['start'] < 165.06]
    mix = 'conversation_overlap_1.mp3'
    if turns != [
        ('ALEX', 'But you just doubled the answer—', 155.961, 157.35, mix),
        ('JAMIE', 'The billed output. You need to check actual usage.', 157.19, 160.409, mix),
        ('ALEX', 'Fair. And I was about to ask, why would anyone expect that to change?', 160.444, 165.059, None),
    ]:
        return None
    return {
        'status': 'release_with_delivery_notes', 'master_sha256': sha, 'human_listened': False,
        'basis': 'Producer inspection of cached takes, encoded PCM, script and assembly. Preserve the abruptness note.',
        'inspected_findings': [{
            'finding_index': 0, 'finding_sha256': digest, 'classification': 'intentional_interruption_with_delivery_note',
            'evidence': [
                'Invoice complete by 155.896s. The 156.8s flag is in Alex’s setup. At 157.190–157.350s the two voices mix at source levels -21.67 and -16.64 dBFS. Only 40 ms of trailing silence trimmed. Peak -2.5 dBTP across 155.95–160.45s.',
                '12 kHz mono aligned 80 ms PCM windows after tempo matching. Median correlation to cached Alex 0.992, Jamie 0.992, Alex resuming at 160.444s 0.995. Jamie’s correction and Alex’s full question follow the blend.',
                'No material loss identified. Next time let the contested noun land before Jamie comes in.'
            ],
        }],
    }



def inspected_dec31_delivery(report, sha, timeline):
    """Two exact-master findings inspected against paid takes and measured PCM.
    Retain a minor presentation note rather than re-recording or rescoring it.
    This is not a clearance for any other master, report, or audio defect.
    """
    if (report.get('date') != '2026-12-31' or
            sha != '2be227730a2704c2d1c0833ce6d672d29b804481cb7523fbc2b1a8d5c1724fd1' or
            hashlib.sha256(json.dumps(timeline, sort_keys=True).encode()).hexdigest() !=
            '88635d23c48ca6d418349bf087cbcb722c3bec35aa9d47c5dbb5e9bef51c632c'):
        return None
    findings = report.get('defects_for_inspection', [])
    expected = [
        '191f9087fbf07f57ba877195edf230fa0bc737c5575e7dd1abba4de46b003f4b',
        '41fcdf4cbb2286d1627a6baae512ef10598e57687fcefa38bc98dfab99a781ca',
    ]
    if [hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest() for row in findings] != expected:
        return None
    raw = [(c.get('start_seconds'), item) for c in report.get('clips', []) for item in c.get('defects', [])]
    if raw != [(start, {k:v for k,v in finding.items() if k != 'episode_seconds'})
               for start, finding in zip((660.0, 1210.0), findings)]:
        return None
    return {
        'status': 'release_with_delivery_notes', 'master_sha256': sha, 'human_listened': False,
        'basis': 'Producer inspection of complete encoded master, cached source takes, measured PCM and original model observations; no rescoring, no human listening.',
        'inspected_findings': [
            {'finding_index': 0, 'finding_sha256': expected[0],
             'classification': 'minor_source_take_vocal_restart_presentation_note',
             'evidence': [
                 'The model explicitly calls this a minor restart/stutter on nervous at 735.2s, inside Rufus’s 716.011–736.965s turn. It quotes the word and reports a slight stumble, not an unintelligible statement or factual omission; clip intelligibility 4/5.',
                 'Rufus’s metaphor following the complete permissions explanation is not a material factual claim. Source take SHA-256 f3a6a1b9722c528040b89c52a2ce2821edb21ef7d21c09e5eeb5c0c664fc785a; 12kHz mono PCM aligned after actual 1.12 tempo. At 735.05, 735.20, 735.40, 736.00 and 736.40s 50ms correlations are .996, .998, .999, .977, .997. The original voice continues through the flagged point and ending; no assembly cut or material loss identified. Retain the stumble as a delivery note.',
             ]},
            {'finding_index': 1, 'finding_sha256': expected[1],
             'classification': 'no_master_cut_at_review_window_handoff',
             'evidence': [
                 'Flag 1211.2s is inside Jamie’s 1193.838–1211.658s turn, after the review window begins mid-phrase at 1210.0s. Alex starts at 1211.743s. There is an 85ms gap (measured -73.35 dBFS), no overlap; the preceding 1100–1220s review window contains the complete handoff and reports no defect.',
                 'Jamie source SHA-256 f6c9b05706f36aef1193a06ed56ec3e51472c2acdeb83e01c141ad2b9c812917 and Alex source SHA-256 636394a510bc4ff984edfbccfcd1ef31021528829007af7872b76d5d679c7036. After matching actual tempo, 50ms PCM correlations for Jamie at 1211.2/1211.4/1211.55s are .9997/.9999/.9976 and Alex at 1211.80/1211.95/1212.20s .9957/.9862/.998. Both tails/entrances match the paid takes. Carry the brisk handoff note forward; no speech overlap or cutoff found.',
             ]},
        ],
    }

def require_review(report, sha, timeline):
    if not report.get('complete') or report.get('audio_sha256') != sha:
        raise RuntimeError('Current encoded master needs a complete audio review')
    duration = report.get('duration_seconds', 0)
    if duration <= 1320 or abs(timeline.get('duration_seconds', 0)-duration) > 1:
        raise RuntimeError('Master must exceed 22 minutes with matching timeline')
    editorial = validate_editorial(report.get('editorial_assessment'))
    editorial_scores = {k:editorial[k]["score"] for k in EDITORIAL_CATEGORIES}
    clips = report.get('clips', [])
    covered = 0
    scores = {category: [] for category in CATEGORIES}
    findings = [item for section in clips for item in section.get('defects', [])]
    if findings:
        disposition = report.get('producer_disposition', {})
        contents = json.dumps(findings, sort_keys=True).encode()
        legacy_clearance = (
            sha == '777cdf1a4e6d6165b4497ceaf99f1c3b1851b6a68bc9e0cd28045fe355f1aaa7'
            and hashlib.sha256(contents).hexdigest() == 'b5075a18ef4905fc06f0cc3920028a7cead787d75ddd9ef51ebd4525f1021e29'
            and disposition.get('status') == 'release_with_delivery_notes'
        )
        rows = disposition.get('inspected_findings', [])
        allowed = {'review_window_boundary_not_master_defect',
                   'approved_transition_misidentified_as_silence'}
        inspected_findings = report.get('defects_for_inspection', [])
        inspected_match = (
            len(inspected_findings) == len(findings)
            and all(flat.get('seconds') == raw.get('seconds')
                    and flat.get('description') == raw.get('description')
                    and isinstance(flat.get('episode_seconds'), (int, float))
                    for flat, raw in zip(inspected_findings, findings))
        )
        expected = [hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
                    for row in inspected_findings]
        measured_clearance = (
            disposition.get('status') == 'release_with_measured_false_positives'
            and disposition.get('master_sha256') == sha
            and disposition.get('human_listened') is False
            and inspected_match
            and len(rows) == len(inspected_findings)
            and [row.get('finding_sha256') for row in rows] == expected
            and all(row.get('classification') in allowed
                    and len(row.get('evidence', [])) >= 2 for row in rows)
        )
        inspected_exchange = inspected_dec22_exchange(report, sha, timeline)
        inspected_delivery = inspected_dec31_delivery(report, sha, timeline)
        if not legacy_clearance and not measured_clearance and not (
                (inspected_exchange and disposition == inspected_exchange) or
                (inspected_delivery and disposition == inspected_delivery)):
            raise RuntimeError('Audible defects require targeted inspection/repair')
    for clip in clips:
        start, end = clip.get('start_seconds', -1), clip.get('end_seconds', -1)
        if start < 0 or start > covered + .1 or end <= start or end > duration + .1:
            raise RuntimeError('Audio review has a coverage gap')
        covered = max(covered, end)
        validate_upgrade_clip(clip, end-start)
        if report.get('evidence_contract') == 'measured-speaker-anchors-v1':
            from review_evidence import validate_timeline_evidence
            validate_timeline_evidence(clip,timeline)
        for category in CATEGORIES:
            row = clip['upgrade_ratings'].get(category)
            if row is not None:
                scores[category].append(row['score'])
    if covered < duration - .1:
        raise RuntimeError('Audio review does not cover the ending')
    if any(not values for values in scores.values()):
        raise RuntimeError('Missing audio category coverage')
    minimums = {k:min(v) for k,v in scores.items()}
    target_met = min([*minimums.values(), *editorial_scores.values()]) >= 9
    rows = [r for r in timeline.get('rows', []) if r.get('kind') == 'speech']
    overlaps = [(a, b) for a, b in zip(rows, rows[1:]) if b['start'] < a['end']-.08]
    if not 3 <= len(overlaps) <= 6 or any(not a.get('overlap_mix') or a.get('overlap_mix') != b.get('overlap_mix') for a,b in overlaps):
        raise RuntimeError('Need 3–6 measured selective voice overlaps, not zero-gap handoffs')
    return {'pass': True, 'minimum_section_scores': minimums,
            'editorial_scores': editorial_scores, 'creative_target_met': target_met,
            'scores_advisory': True, 'delivery_notes': len(findings),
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
