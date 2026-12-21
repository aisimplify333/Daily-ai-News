"""Reuse approved monthly cast artwork without text overlays or face cropping."""
import datetime
import json
import shutil
from pathlib import Path


def monthly_cover(date, root=Path('.')):
    root = Path(root)
    month = datetime.date.fromisoformat(date).month
    manifest_path = root / 'assets/cover_rotation_manifest.json'
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    name = manifest.get('rotation_pattern', {}).get(str(month))
    if name:
        relative = Path(name) if str(name).startswith('assets/') else Path('assets') / name
    else:
        relative = Path(manifest.get('selected_cover') or 'assets/cover_trio_master.png')
    if relative.is_absolute() or '..' in relative.parts:
        raise ValueError('Artwork must be a repository-relative approved asset')
    if not (root / relative).is_file():
        raise FileNotFoundError(f'Approved monthly artwork unavailable: {relative}')
    return relative


def _rss_png_size_ok(path):
    try:
        with path.open('rb') as image:
            header = image.read(24)
    except OSError:
        return False
    if len(header) != 24 or not header.startswith(b'\x89PNG\r\n\x1a\n'):
        return False
    width = int.from_bytes(header[16:20], 'big')
    height = int.from_bytes(header[20:24], 'big')
    return width == height and 1400 <= width <= 3000


def rss_cover(relative, root=Path('.')):
    """Keep each episode's cast art stable when the monthly selection changes."""
    relative = Path(relative)
    if relative.suffix.lower() != '.png' or _rss_png_size_ok(Path(root) / relative):
        return relative
    # The approved 1254px originals have 2048px exports from rotate_cover_art.
    # Never link dated items to current_cover.png, which changes every month.
    if relative.parent == Path('assets'):
        export = relative.parent / 'rss' / relative.name
        if _rss_png_size_ok(Path(root) / export):
            return export
    return Path('assets/cover.png')


def create_art(title, date, root=Path('.')):
    # Preserve the interface; episode titles belong in metadata, never on faces.
    root = Path(root)
    relative = monthly_cover(date, root)
    source = root / relative
    directory = root / 'episode_art'
    directory.mkdir(exist_ok=True)
    paths = {'source': relative.as_posix(), 'policy': 'monthly_cast_art_unchanged'}
    for label in ('cover', 'thumbnail'):
        path = directory / f'{date}-{label}{source.suffix}'
        shutil.copyfile(source, path)
        paths[label] = str(path)
    return paths
