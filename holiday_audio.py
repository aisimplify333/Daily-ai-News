"""Optional date-bound Christmas foley. No model calls or changes to show assets."""
import hashlib
import json
import re
from pathlib import Path

DATE = '2026-12-25'
ROOT = Path(__file__).parent / 'specialty_audio' / 'christmas_2026'


def _load(date, name, root, audit):
    if date != DATE:
        return None
    from pydub import AudioSegment
    audit.update(applied=False, reason='holiday_asset_unavailable', requested_asset=name)
    try:
        manifest = json.loads((root / 'manifest.json').read_text())
        if manifest['episode_date'] != date or name not in ('bells', 'gift', 'dispatch'):
            return None
        row = manifest['assets'][name]
        if Path(row['file']).name != row['file']:
            return None
        path = root / row['file']
        if hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
            audit['reason'] = 'holiday_asset_hash_mismatch'
            return None
        clip = AudioSegment.from_file(path)
        if not clip.rms or abs(len(clip) / 1000 - row['seconds']) > .15:
            audit['reason'] = 'holiday_asset_measurement_failed'
            return None
        audit.update(asset=path.name, sha256=row['sha256'], provider='Sound',
                     review_basis=manifest['review_basis'])
        return clip
    except Exception:
        return None


def prepare_effect(date, name, destination, audit, root=ROOT):
    """Standalone effects between speech turns; retain legacy cues separately."""
    if date != DATE:
        return None
    try:
        clip = _load(date, name, Path(root), audit)
        if clip is None or name not in ('bells', 'gift'):
            return None
        # Preserve transients, avoid a loud pop at the next speech boundary.
        clip = clip.apply_gain(min(-25-clip.dBFS, -5-clip.max_dBFS, 20))
        clip.export(destination, format='mp3', bitrate='192k').close()
        audit.update(applied=True, reason='holiday_effect_inserted',
                     duration_seconds=len(clip)/1000, effect_dbfs=round(clip.dBFS, 2),
                     placement='between speech turns')
        return Path(destination)
    except Exception:
        audit.update(applied=False, reason='holiday_effect_mix_failed')
        return None


def mix_dispatch(date, voice_path, destination, text, audit, root=ROOT):
    """Only under explicit imagined holiday shipping scene, never fabricated reportage."""
    if date != DATE:
        return None
    audit.update(applied=False, reason='no_matching_imagined_dispatch')
    if not (re.search(r'\b(?:picture|imagine)\b', text, re.I) and
            re.search(r'\b(?:(?:shipping|dispatch|warehouse) (?:office|desk)|packing station)\b', text, re.I)):
        return None
    try:
        from pydub import AudioSegment
        clip = _load(date, 'dispatch', Path(root), audit)
        if clip is None:
            return None
        voice = AudioSegment.from_file(voice_path)
        bed = clip[:len(voice)]
        if not bed.rms or not voice.rms:
            return None
        # Conservative static ducking: preserve voice timing and cap loud transients.
        gain = min(-34-bed.dBFS, voice.dBFS-19-bed.dBFS, -18-bed.max_dBFS)
        bed = bed.apply_gain(gain).fade_in(100).fade_out(min(700, len(bed)))
        mixed = voice.overlay(bed)
        if mixed.max_dBFS > -1:
            mixed = mixed.apply_gain(-1-mixed.max_dBFS)
        mixed.export(destination, format='mp3', bitrate='192k').close()
        audit.update(applied=True, reason='holiday_dispatch_mixed',
                     duration_seconds=len(bed)/1000, bed_dbfs=round(bed.dBFS, 2),
                     placement='under imagined Rufus dispatch')
        return Path(destination)
    except Exception:
        audit.update(applied=False, reason='holiday_dispatch_mix_failed')
        return None
