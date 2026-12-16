from writer_room_v3_1 import _deterministic_structure_repair
import pytest

def script(numbers):
    return "\n".join(f"### SEGMENT {n} — Heading\nALEX: Preserved turn {i}.\n[SPONSOR]" for i, n in enumerate(numbers))

def test_repeated_heading_preserves_every_non_heading_line():
    original = script([1, 2, 3, 3, 4, 5])
    repaired = _deterministic_structure_repair(original, {}, {})
    assert repaired.count("### SEGMENT") == 5
    assert [x for x in repaired.splitlines() if not x.startswith("###")] == [x for x in original.splitlines() if not x.startswith("###")]
    assert _deterministic_structure_repair(repaired, {}, {}) == repaired

@pytest.mark.parametrize("numbers", [[1,2,3,3,5], [1,2,3,2,4,5], [1,2,3,4,5,6]])
def test_invalid_structure_stays_visible_to_gate(numbers):
    original = script(numbers)
    assert _deterministic_structure_repair(original, {}, {}) == original

def test_missing_opening_header_is_restored_without_changing_spoken_lines():
    original = "\n".join([
        "ALEX: Cold open.",
        "[MUSIC]",
        "ALEX: Welcome to The AI Edge.",
        "ALEX: Today’s episode is brought to you by The Ledger.",
        "ALEX: Subscribe at T-H-E-L-E-D-G-R dot I-O.",
        script([2, 3, 4, 5]),
    ])
    repaired = _deterministic_structure_repair(original, {}, {})
    assert repaired.startswith("### SEGMENT 1 — Cold Open and Welcome\n")
    assert repaired.count("### SEGMENT") == 5
    assert _deterministic_structure_repair(repaired, {}, {}) == repaired
    assert [line for line in repaired.splitlines() if not line.startswith("###")] == [
        line for line in original.splitlines() if not line.startswith("###")
    ]
