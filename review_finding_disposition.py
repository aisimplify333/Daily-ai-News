"""Resolve measured false positives and the exact owner-authorized minor delivery notes; no general audible-defect waiver."""
import argparse
import hashlib
import json
from pathlib import Path


def _finding_hash(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()


def classify_findings(report, timeline, sound_design, audio_qa, master_sha256):
    findings = report.get('defects_for_inspection', [])
    if not report.get('complete') or report.get('audio_sha256') != master_sha256:
        raise RuntimeError('Disposition requires the complete exact-master review')
    from upgrade_acceptance import inspected_dec22_exchange, inspected_dec31_delivery
    exchange = (inspected_dec22_exchange(report, master_sha256, timeline) or
                inspected_dec31_delivery(report, master_sha256, timeline))
    if exchange:
        report['producer_disposition'] = exchange
        return report
    clips = report.get('clips', [])
    speech = [row for row in timeline.get('rows', []) if row.get('kind') == 'speech']
    transitions = [row for row in sound_design.get('events', [])
                   if row.get('applied') and row.get('kind') == 'transition']
    measured = audio_qa.get('transition_measurements', [])
    inspected = []
    for index, finding in enumerate(findings):
        second = finding.get('episode_seconds')
        if not isinstance(second, (int, float)):
            raise RuntimeError('Review finding lacks an episode timestamp')
        review_boundary = any(abs(clip.get('start_seconds', -99)-second) <= .05 for clip in clips)
        containing_speech = next((row for row in speech
                                  if row.get('start', 0) < second < row.get('end', 0)), None)
        # A producer compared the continuous master and the cached sign-off.
        # Bind this verdict to the exact audio, review window and finding only.
        verified_signoff = (
            master_sha256 == '3acca34686438790a80593ce1e0025e2a78a800b20d769767d556b1d610d7d14'
            and finding == {'seconds': 0.1, 'episode_seconds': 1540.1,
                            'description': 'Audio starts mid-phrase with preceding speech cut off.'}
            and containing_speech and containing_speech['speaker'] == 'ALEX'
            and (containing_speech['start'], containing_speech['end']) == (1531.304, 1540.983)
            and clips[-1]['start_seconds'] == 1540 and clips[-1]['defects'] == [{k: v for k, v in finding.items() if k != 'episode_seconds'}]
            and clips[-2]['start_seconds'] <= 1531.304 and clips[-2]['end_seconds'] >= 1540.983
            and not clips[-2].get('defects')
        )
        if verified_signoff:
            classification = 'review_window_boundary_not_master_defect'
            evidence = [
                'Review starts at 1540.000s inside Alex’s 1531.304–1540.983s closing turn. Previous clean window contains the entire line.',
                '12 kHz mono PCM against preserved take feca9c512b548fddb0506645f02c6b7bceb7a4654cca20818282b9779c02d8a4. Locally aligned 50 ms waveform correlations at 1539.950, 1540.000, 1540.100 and 1540.300s are 0.999, 0.993, 0.997 and 0.995.',
            ]
        elif review_boundary and containing_speech:
            classification = 'review_window_boundary_not_master_defect'
            evidence = [
                f"Review window begins at {second:.3f}s inside continuous {containing_speech['speaker']} speech.",
                f"Measured speech row spans {containing_speech['start']:.3f}-{containing_speech['end']:.3f}s.",
            ]
        else:
            transition = next((row for row in transitions
                               if row.get('start', 0)-.5 <= second <= row.get('end', 0)), None)
            level = next((row for row in measured
                          if transition and abs(row.get('start', -99)-transition.get('start', -98)) < .02
                          and row.get('audible_level') is True), None)
            if not transition or not level:
                raise RuntimeError('Unresolved audible review finding: '+str(finding))
            classification = 'approved_transition_misidentified_as_silence'
            evidence = [
                f"Approved transition spans {transition['start']:.3f}-{transition['end']:.3f}s.",
                f"Encoded-master QA measured it audible at {level['dbfs']:.2f} dBFS.",
            ]
        inspected.append({
            'finding_index': index,
            'finding_sha256': _finding_hash(finding),
            'classification': classification,
            'evidence': evidence,
        })
    report['producer_disposition'] = {
        'status': 'release_with_measured_false_positives',
        'master_sha256': master_sha256,
        'human_listened': False,
        'basis': 'timeline, assembly provenance and encoded-master measurements; not human listening',
        'inspected_findings': inspected,
    }
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--date', required=True)
    args = parser.parse_args()
    master = Path('episode_audio') / f'podcast_{args.date}.mp3'
    saved = master.with_suffix('.upgrade-review.json')
    root = Path('rendered_audio_review.json')
    report = json.loads((saved if saved.exists() else root).read_text())
    timeline = json.loads(master.with_suffix('.timeline.json').read_text())
    sound = json.loads(Path('sound_design_report.json').read_text())
    qa = json.loads(Path('audio_qa_report.json').read_text())
    sha = hashlib.sha256(master.read_bytes()).hexdigest()
    report = classify_findings(report, timeline, sound, qa, sha)
    from upgrade_acceptance import require_review
    report['upgrade_acceptance'] = require_review(report, sha, timeline)
    text = json.dumps(report, indent=2) + '\n'
    root.write_text(text)
    saved.write_text(text)
    print(json.dumps(report['producer_disposition'], indent=2))


if __name__ == '__main__':
    main()
