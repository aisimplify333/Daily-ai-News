from review_finding_disposition import classify_findings


def test_classifies_measured_transition_and_review_boundary_false_positives():
    findings = [
        {'seconds': 80.5, 'description': 'silence', 'episode_seconds': 1400.5},
        {'seconds': 0.0, 'description': 'trailing fragment', 'episode_seconds': 1430.0},
    ]
    report = {
        'complete': True,
        'audio_sha256': 'abc',
        'defects_for_inspection': findings,
        'clips': [{'start_seconds': 1320.0}, {'start_seconds': 1430.0}],
    }
    timeline = {'rows': [
        {'kind': 'speech', 'speaker': 'RUFUS', 'start': 1421.728, 'end': 1430.516},
    ]}
    sound = {'events': [
        {'applied': True, 'kind': 'transition', 'start': 1400.757, 'end': 1403.757},
    ]}
    qa = {'transition_measurements': [
        {'start': 1400.757, 'end': 1403.757, 'dbfs': -23.03, 'audible_level': True},
    ]}
    result = classify_findings(report, timeline, sound, qa, 'abc')
    rows = result['producer_disposition']['inspected_findings']
    assert [row['classification'] for row in rows] == [
        'approved_transition_misidentified_as_silence',
        'review_window_boundary_not_master_defect',
    ]
    assert result['producer_disposition']['human_listened'] is False
