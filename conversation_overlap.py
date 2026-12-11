"""Selective two-voice mixes; preserve source takes and record actual placement."""
import copy
import hashlib
import json
import re
from pathlib import Path

from pydub import AudioSegment
from pydub.silence import detect_leading_silence
from dialogue_direction import sponsor_text

EFFECTIVE_DATE = '2026-12-14'


def eligible(left, right):
    a, b = left.get('text', '').strip(), right.get('text', '').strip()
    protected = r"\d|\b(?:not|no|never|isn't|isn’t|death|died|killed|layoff|victim|testimony|according|reports?|million|billion)\b"
    return (left.get('speaker') != right.get('speaker')
            and left.get('segment') == right.get('segment')
            and a.endswith(('—', '–')) and 3 <= len(a.split()) <= 18
            and 2 <= len(b.split()) <= 18
            and not sponsor_text(a + ' ' + b)
            and not re.search(protected, a + ' ' + b, re.I)
            and not left.get('sound_design', {}).get('applied')
            and not right.get('sound_design', {}).get('applied'))


def mix_pair(left, right, milliseconds=160):
    """Mix speech tails, not just file containers; remove only detected edge silence."""
    left = left.set_frame_rate(44100).set_channels(2)
    right = right.set_frame_rate(44100).set_channels(2)
    tail = detect_leading_silence(left.reverse(), silence_threshold=-42, chunk_size=5)
    head = detect_leading_silence(right, silence_threshold=-42, chunk_size=5)
    if tail > 500 or head > 500 or min(len(left)-tail, len(right)-head) < 500:
        return None
    left = left[:len(left)-tail] if tail else left
    right = right[head:]
    ms = max(120, min(220, milliseconds))
    if left[-ms:].dBFS < -38 or right[:ms].dBFS < -38:
        return None
    # Both voices remain audible throughout the blend; no speech crossfade/cut.
    blend = (left[-ms:] - 3).overlay(right[:ms] - 3)
    mixed = left[:-ms] + blend + right[ms:]
    return mixed, len(left), len(left)-ms, {'milliseconds': ms,
        'left_silence_trim_ms': tail, 'right_silence_trim_ms': head,
        'left_overlap_dbfs': round(left[-ms:].dBFS, 2),
        'right_overlap_dbfs': round(right[:ms].dBFS, 2)}


def prepare_overlaps(files, markers, directory, date):
    """Merge at most six spaced, explicitly written cut-ins and remap the timeline."""
    if date < EFFECTIVE_DATE:
        return files, markers, {'events': [], 'enabled': False}
    directory = Path(directory)
    rows = copy.deepcopy(markers)
    speech = [r for r in rows if r.get('kind') == 'speech']
    pairs, used, last_turn = {}, set(), -10
    for turn, (left, right) in enumerate(zip(speech, speech[1:])):
        if len(pairs) >= 6 or turn - last_turn < 8 or not eligible(left, right):
            continue
        i, j = left['start_index'], right['start_index']
        if left['end_index'] != i+1 or right['end_index'] != j+1 or j != i+1:
            continue
        if i in used or j in used:
            continue
        # A transition/entrance must never be pulled into a speech overlap.
        if any(r.get('kind') != 'speech' and i < r['start_index'] <= j for r in rows):
            continue
        mixed = mix_pair(AudioSegment.from_file(files[i]), AudioSegment.from_file(files[j]))
        if mixed is None:
            continue
        audio, left_end, right_start, evidence = mixed
        target = directory / f'conversation_overlap_{len(pairs)+1}.mp3'
        audio.export(target, format='mp3', bitrate='192k')
        pairs[i] = (target, left, right, left_end, right_start, evidence)
        used.update((i, j)); last_turn = turn
    output, boundaries, events = [], {}, []
    i = 0
    while i < len(files):
        boundaries[i] = len(output)
        if i not in pairs:
            output.append(files[i]); i += 1
            continue
        target, left, right, left_end, right_start, evidence = pairs[i]
        boundaries[i+1] = len(output)
        left['end_offset_seconds'] = left_end/1000
        right['start_offset_seconds'] = right_start/1000
        for row in (left, right):
            row['overlap_mix'] = target.name
        events.append(dict(evidence, speakers=[left['speaker'], right['speaker']],
            texts=[left['text'], right['text']], mix=target.name,
            source_sha256=[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in files[i:i+2]]))
        output.append(target); i += 2
    boundaries[len(files)] = len(output)
    for row in rows:
        row['start_index'] = boundaries[row['start_index']]
        if 'end_index' in row:
            row['end_index'] = boundaries[row['end_index']]
    report = {'enabled': True, 'basis': 'measured two-voice assembly, not listening approval',
              'events': events, 'count': len(events)}
    Path('conversation_overlap_report.json').write_text(json.dumps(report, indent=2))
    return output, rows, report
