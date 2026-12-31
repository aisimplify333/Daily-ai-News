"""The director sees prior plans and reports requested, not audible, range."""
import json

from performance_plan import build_plan


def test_prior_moods_visible_without_extra_calls_or_forced_moods(tmp_path):
    script = (
        "ALEX: Where does the money go?\n"
        "RUFUS: Splendid, another invoice.\n"
        "JAMIE: I can test that.\n"
        "RUFUS: The outcome surprised me.\n"
        "ALEX: The Ledger brings you the show."
    )
    seen = []
    moods = ["curiosity", "dry_wit", "delight", "delight", "amused"]

    def direct(prompt):
        seen.append(json.loads(prompt.split(
            "\nPRIOR VALID DIRECTIONS (planned, not audio; no quotas):\n")[1].split(
                "\nTARGET TURNS:\n")[0]))
        turns = json.loads(prompt.split("\nTARGET TURNS:\n")[-1])
        return json.dumps({"directions": [
            {"id": turn["id"], "mood": moods[turn["id"]], "reason": "context"}
            for turn in turns
        ]})

    path = tmp_path / "performance_plan.json"
    result = build_plan(script, direct, path=path, batch_size=2)
    assert result["complete"]
    assert result["requested_calls"] == 3
    assert seen[0] == {}
    assert seen[1]["RUFUS"] == {"dry_wit": 1}
    assert seen[2]["RUFUS"] == {"dry_wit": 1, "delight": 1}
    assert result["planned_mood_distribution"]["RUFUS"] == {"dry_wit": 1, "delight": 1}
    assert result["planned_mood_distribution"]["JAMIE"] == {"delight": 1}
    assert result["planned_mood_distribution"]["ALEX"] == {"curiosity": 1}
    assert result["directions"][-1]["mood"] == "neutral"
    assert result["listened"] is False
    assert [r["text"] for r in result["directions"]] == [
        line.split(": ", 1)[1] for line in script.splitlines()]


def test_recovery_does_not_change_existing_director_prompt(tmp_path):
    seen = []
    def direct(prompt):
        seen.append(prompt)
        return json.dumps({"directions": [{"id": 0, "mood": "dry_wit"}]})
    result = build_plan("RUFUS: Splendid.", direct, path=tmp_path/"legacy.json",
                        creative_feedback=False)
    assert result["complete"]
    assert "PRIOR VALID DIRECTIONS" not in seen[0]
    assert "not as a default for being British" not in seen[0]
    assert result["directions"][0]["mood"] == "dry_wit"
