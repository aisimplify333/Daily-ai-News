# Conversation upgrade — December 7

## Problem and resulting behavior
Monday's transcript announced a joke, cut off an interesting chip/software connection,
spent time justifying an imaginary foyer, and closed with two listener questions and
two sponsor credits. Existing aspirational cast instructions did not prevent those
defects. This change repairs the assembly path and aligns planning, writing, bounded
editing and acceptance around a deeper conversation.

- Closing normalization removes the observed duplicate credit and `Your turn:` poll
  variant before emitting the canonical close. Substantive editorial references to
  The Ledger survive; normalization is idempotent.
- Plan roughly 50/28/22 core discussion when evidence warrants lead depth, with an
  overall 25–30 minute preference. All length remains advisory. No padding, hard
  ceiling, accelerated voices or full regeneration for length.
- Plan the strongest follow-up and what evidence could change an interpretation.
  Cast motives are consistent; positions and alliances are not fixed. Shared brief
  reaches core writer, scene editor, feature writer and performance planner.
- Rufus defaults to a substantive global desk exchange. Location is optional when
  it explains the sourced mechanism. Both modes satisfy editorial acceptance, with
  existing navigation and studio interaction preserved.
- Jamie keeps attribution and hypothetical framing without reading evidence
  bookkeeping aloud. Real results require real sources; supplied practitioner
  contributions require permission. No invented guests or purported hands-on tests.
- Advisory craft findings cite exact transcript lines; existing bounded editors
  receive them. These are not new publication gates or numerical quality claims.
- A post-publication report reviews the latest ten saved transcripts. Analytics
  remain explicitly unknown until comparable platform exports are available.
- Rendered-audio review now asks for evidence of responsive replies, space for
  meaning, forced laughter and uniform intensity. Provider metadata is not proof.

## Concrete audition
`auditions/conversation_upgrade.py` renders a 14-turn hypothetical memory-portability
exchange using current Charon/Sulafat/Iapetus voices. No news claims, voice changes,
feed mutation or existing-master regeneration. Each take and hash is preserved.
One model audio evaluation follows; it is not human listening or an A/B causal test.
Automatic reruns refuse further paid generation; inspect saved takes after failure.
The branch-only marker workflow runs once for this preview; ordinary production
code commits do not start full episodes.

## Validation and rollout
Run `python -m pytest -q`, `python preflight_guard_v3_1.py`, and `git diff --check`.
CI repeats the offline suite. Follow the bounded audition's result and preserve its
actual status. This document describes implementation, not a listening verdict.
The first new daily episode and the next ten published episodes provide the real
production evidence. Do not rewrite Monday's completed master.

Review opening retention, completion, returning listeners and clip-to-episode visits
using comparable windows and actual platform exports. Small samples are directional.
No baseline, traffic or growth numbers are invented. Existing marketing packages
remain distinct from native platform posting; this change does not claim new uploads.

Rollback: revert this upgrade commit on main; retained audio and recovery artifacts
are unaffected. Never delete the archive or regenerate completed episodes to roll back.
