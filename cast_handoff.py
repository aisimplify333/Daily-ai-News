"""Associate a dated cast cut with its master without implying native publication."""
import datetime
import hashlib
import json
from pathlib import Path


def digest(path):
    checksum = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            checksum.update(chunk)
    return checksum.hexdigest()


def cast_file(root, date):
    """Use the portrait edit only if the actual MP4 matches the dated review."""
    root = Path(root)
    path = root / 'distribution' / date / 'cast-promo' / 'cast_clip.mp4'
    if not path.is_file():
        return None
    try:
        audit = json.loads(path.with_name('review.json').read_text(encoding='utf-8'))
        master = root / 'episode_audio' / f'podcast_{date}.upgrade-review.json'
        saved = json.loads(master.read_text(encoding='utf-8'))
        if (saved.get('date') == date and saved.get('audio_sha256')
                and audit.get('audio_sha256') == saved.get('audio_sha256')
                and audit.get('clip_sha256') == digest(path)
                and 20 <= float(audit['duration']) <= 45):
            return path.relative_to(root).as_posix()
    except (AttributeError, KeyError, TypeError, ValueError, OSError):
        pass
    return None


def connect(root, date):
    root = Path(root)
    if datetime.date.fromisoformat(date).isoformat() != date:
        raise ValueError('Expected YYYY-MM-DD')
    target = root / 'distribution' / date / 'package.json'
    payload = json.loads(target.read_text(encoding='utf-8'))
    path = cast_file(root, date)
    if payload.get('date') != date or not path:
        raise ValueError('Check dated package, master review and actual cut before promotion')
    payload['clip_file'] = path
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    import sys
    connect(Path('.'), sys.argv[1])
