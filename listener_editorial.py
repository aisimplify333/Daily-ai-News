"""Free editorial diagnostics; never an entertainment rating or publishing gate."""
import re
from collections import Counter
from dialogue_direction import PERFORMANCE_DIRECTION
from crew_direction import CREW_DIRECTION


EDITORIAL_DIRECTION = """
EDITORIAL BRIEF — The AI Edge:
1. Explain consequential AI developments from the last 24-48 hours. Newsworthiness
   and source quality come first. Three stories need separate questions and payoffs.
   Identify what changed, who benefits and what the listener can do or watch.
   For each story use one familiar everyday example (clearly hypothetical if invented),
   and explain technical terms in ordinary language on first use. Write for an interested
   commuter, not only an enterprise buyer. Avoid making all three stories one risk thesis.
   Where equally important sourced news permits, include useful progress or discovery
   alongside accountability; never invent good news to force emotional balance.
2. Curiosity, delight, disagreement and affection can all move a scene. Seek actual
   useful progress without a positivity quota. Never manufacture danger or hope.
   No permanent villains, designated loser or required change of mind.
3. Across each scene, develop evidence, a revealing example or a useful implication.
   Allow brief friendship and humor beats without making every line carry a new fact. If it repeats a settled point, cut it. Do not force one thesis across
   all stories or pad the runtime. Use roughly 50/28/22 as flexible discussion guidance when the lead earns it.
   A worthwhile lead can take more than half; do not force equal depth or pad the others.
4. Preserve source qualifications. Proposals are not agreements; allegations are not
   findings. A vendor claim is not independent proof. Missing from a short summary
   does not mean nonexistent. Never invent listener submissions, votes or testimonials.
5. Include a natural self-contained exchange a listener could send to a friend:
   name the subject, explain the surprising fact, then land a useful or funny payoff.
   Never announce a 'shareable moment'. Use supplied history only; retire stale bits.
6. Explain the headline early and end with a specific answer or honest uncertainty.
   Keep the opening brief, give each story audible navigation, and leave the listener
   more capable. Instructions and automated checks are not entertainment ratings.
7. Daily freshness includes the argument and the jokes. Do not replay yesterday's
   launch as today's discovery or claim 'now we have the actual product' unless a
   separately sourced new release establishes that change. A callback is brief,
   accurately dated, and earns its place with a new fact. Avoid recycling recent
   quips such as 'professionally enthusiastic'; write reactions to this story.
8. Sustain the friendship inside each story, not only the cold open. Build a
   response chain: specific claim, colleague's genuine challenge or affectionate
   tease, a reply that addresses it, and a third host's useful clarification or
   comic escalation. Then advance the reporting. Change who initiates and who
   allies; never enforce a repeating three-person speaking order.
   Alex asks what the audience needs and reconnects the debate to its stakes.
   Jamie brings delight, impatience or skepticism earned by the example. Rufus
   can be visibly excited by a major markets story while retaining understated
   British wit. No hostile pile-ons, scripted consensus or mandatory reversal.
   Use a brief inside-joke callback only when supplied memory supports it; give
   newcomers enough context, develop the joke, and retire it before repetition.
   Vary intensity: short volleys around a consequential disagreement, room for a
   clear explanation, then a reaction with a payoff. Do not manufacture facts,
   laughter counts or drama as substitutes for stakes.
9. After a concern is answered, move to the strongest remaining evidence or concrete
   example. Do not restart the same vendor-lock-in/governance debate under three
   different headlines. Let one host explain a thought, then have a colleague respond
   to its actual implication. Favor warm, specific humor over generic skeptical filler.
   End each discussion once its question is answered; do not pad to a word target.
""".strip() + "\n\n" + PERFORMANCE_DIRECTION + "\n\n" + CREW_DIRECTION


def story_turns(script):
    """Count editorial dialogue separately from house ads and navigation."""
    rows = {2: [], 3: [], 4: []}
    segment = None
    for line in (script or '').splitlines():
        header = re.match(r'^###\s*SEGMENT\s*([1-5])\b', line, re.I)
        if header:
            segment = int(header[1])
            continue
        turn = re.match(r'^(ALEX|JAMIE|RUFUS):\s*(.+)', line.strip(), re.I)
        if segment in rows and turn:
            text = turn[2]
            if re.search(r'the ledger|theledgr|t-h-e-l-e-d-g-r|sponsor|follow the ai edge', text, re.I):
                continue
            rows[segment].append((turn[1].upper(), text))
    return rows


def editorial_diagnostics(script):
    rows = story_turns(script)
    counts = {segment: sum(len(re.findall(r"\b[\w'-]+\b", text)) for _, text in turns)
              for segment, turns in rows.items()}
    total = sum(counts.values())
    sentences = Counter()
    for turns in rows.values():
        for _, text in turns:
            for sentence in re.split(r'[.!?]+', text):
                normalized = ' '.join(re.findall(r'\w+', sentence.lower()))
                if len(normalized.split()) >= 9:
                    sentences[normalized] += 1
    repeated = [text for text, count in sentences.items() if count > 1]
    flags = []
    if total >= 300:
        if any(count / total > .70 for count in counts.values()):
            flags.append('story_pacing_dominance: one discussion exceeds 70 percent of editorial words; inspect, do not truncate')
        if any(count / total < .15 for count in counts.values()):
            flags.append('story_pacing_thin: one discussion has under 15 percent of editorial words')
    if repeated:
        flags.append('recycled_dialogue: repeated substantial sentences; replace with new evidence or cut')
    from conversation_craft import diagnose
    craft = diagnose(script)
    flags.extend(row['code'] for row in craft['findings'])
    return {
        'conversation_craft': craft,
        'basis': 'transcript heuristics only; no listening or audience measurement',
        'blocking': False,
        'story_words': counts,
        'story_word_shares': {k: round(v / total, 3) if total else 0 for k, v in counts.items()},
        'repeated_sentences': repeated[:12],
        'flags': flags,
    }


def expansion_segment(script):
    """Deepen the most underweight existing story, not always the final discussion."""
    rows = story_turns(script)
    counts = editorial_diagnostics(script)['story_words']
    available = [segment for segment in rows if rows[segment]]
    if not available:
        return None
    weights = {2: .50, 3: .28, 4: .22}
    return min(available, key=lambda segment: counts[segment] / weights[segment])


