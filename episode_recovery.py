"""Explicit same-day recovery of saved research and writing; normal QA still runs."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo


def production_date():
    """Return the explicitly pinned recovery date or the New York broadcast date."""
    requested = os.getenv("RECOVERY_RUN_DATE", "").strip()
    if requested:
        dt.date.fromisoformat(requested)
        return requested
    return dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()


def load_recovery(date_str):
    folder = os.getenv("EPISODE_RECOVERY_DIR", "").strip()
    if not folder:
        return None
    root = Path(folder)
    slate = json.loads((root / "grounded_story_slate.json").read_text())
    decision = json.loads((root / "story_slate_decision.json").read_text())
    now = dt.datetime.now(dt.timezone.utc)
    if date_str != now.astimezone(ZoneInfo('America/New_York')).date().isoformat() or slate.get("date") != date_str or decision.get("date") != date_str:
        raise ValueError("Recovery requires today's matching dated research and storyboard")
    stories = slate.get("selected", [])
    board = decision.get("v3_3_debate_board", {})
    if not 3 <= len(stories) <= 5 or not board.get("published_title"):
        raise ValueError("Incomplete recovery research or storyboard")
    from retrospective_slate import is_approved_slate
    historical = is_approved_slate(stories, date_str)
    if any(s.get('retrospective') is True for s in stories) and not historical:
        raise ValueError('Retrospective recovery slate is not approved')
    for story in stories:
        if not historical:
            published = dt.datetime.fromisoformat(story["published_at"].replace("Z", "+00:00"))
            age = (now - published).total_seconds() / 3600
            if not -6 <= age <= 48 or not story.get("grounded") or not story.get("facts"):
                raise ValueError("Recovery source is stale or incomplete; fresh research required")
    from episode_freshness import assert_fresh_episode
    assert_fresh_episode(stories, date_str, board["published_title"])
    script = (root / f"script_fact_repaired_{date_str}.txt").read_text()
    # A reviewed patch is keyed to this exact saved draft, never to the live master.
    digest = hashlib.sha256(script.encode("utf-8")).hexdigest()
    edits = Path(__file__).parent / "producer_desk" / "recovery_edits" / f"{date_str}-{digest}.json"
    reviewed_jamie_case = None
    if edits.is_file():
        packet = json.loads(edits.read_text())
        if isinstance(packet, dict):
            title = packet.get("published_title", "").strip()
            if title:
                board["published_title"] = title
            # Carry the verified lead and closing question through to the public notes.
            for field in ("listener_question", "episode_hook", "central_fight", "opening_question"):
                if field in packet:
                    value = packet[field]
                    if not isinstance(value, str) or not value.strip():
                        raise ValueError("Empty recovery board field: " + field)
                    board[field] = value.strip()
            order = packet.get("story_order")
            if order is not None:
                if sorted(order) != list(range(len(stories))):
                    raise ValueError("Reviewed story order must preserve every story exactly once")
                stories = [stories[index] for index in order]
            for raw_index, updates in packet.get("verified_story_overrides", {}).items():
                index = int(raw_index)
                if not 0 <= index < len(stories) or not isinstance(updates, dict):
                    raise ValueError("Reviewed story override is invalid")
                stories[index].update(updates)
            assert_fresh_episode(stories, date_str, board["published_title"])
            if "reviewed_jamie_case" in packet:
                from jamie_transformation import valid_case
                case = packet["reviewed_jamie_case"]
                if (not isinstance(case, dict) or case.get("episode_date") != date_str
                        or not valid_case(case) or case.get("source_acceptance") !=
                        "producer_checked_primary_source_for_dated_recovery"):
                    raise ValueError("Invalid source-verified Jamie recovery case")
                reviewed_jamie_case = case
            reviewed_edits = packet.get("script_edits", [])
            reviewed_script = packet.get("reviewed_script")
            if reviewed_script is not None:
                if not isinstance(reviewed_script, str) or not reviewed_script.strip() or reviewed_edits:
                    raise ValueError("Provide one nonempty reviewed script or exact script edits")
                script = reviewed_script
        else:
            reviewed_edits = packet
        for old, new in reviewed_edits:
            if script.count(old) != 1:
                raise ValueError("Reviewed recovery edit did not match exactly once")
            script = script.replace(old, new, 1)
    if not script.strip():
        raise ValueError("Empty recovery script")
    return {"stories": stories, "board": board, "script": script,
            "reviewed_jamie_case": reviewed_jamie_case}


