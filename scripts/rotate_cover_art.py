"""Refresh the episode portrait only. The root cover and channel stay with the trio."""
import datetime as dt
import json
import os
from pathlib import Path
import shutil
from zoneinfo import ZoneInfo


def rotate(root, now, override=""):
    root = Path(root)
    assets = root / "assets"
    path = assets / "cover_rotation_manifest.json"
    data = json.loads(path.read_text())
    month = now.astimezone(ZoneInfo("America/New_York")).month
    pattern = data["rotation_pattern"]
    # The manual workflow still accepts the original filenames.
    aliases = {"cover_alex.png": "edge_alex.png", "cover_jamie.png": "edge_jamie.png",
               "cover_rufus.png": "edge_rufus.png", "cover.png": "rss/cover_trio_master.png",
               "cover_trio_master.png": "rss/cover_trio_master.png"}
    name = aliases.get(override, override) or pattern[str(month)]
    if name not in aliases.values():
        raise ValueError("Unknown episode portrait")
    src = assets / name
    with src.open("rb") as stream:
        header = stream.read(24)
    if (header[:8] != b"\x89PNG\r\n\x1a\n" or header[16:24] != (2048).to_bytes(4, 'big') * 2):
        raise ValueError("Expected approved square 2048px episode artwork")
    shutil.copyfile(src, assets / "current_cover.png")
    data.update(updated_utc=now.astimezone(dt.timezone.utc).isoformat(),
                selected_cover="assets/" + name, month=month, manual_override=bool(override))
    path.write_text(json.dumps(data, indent=2) + "\n")
    print("Episode portrait", name)


if __name__ == "__main__":
    rotate(Path(__file__).resolve().parents[1], dt.datetime.now(dt.timezone.utc),
           os.getenv("COVER_ART_OVERRIDE", "").strip())
