"""Date-bound, producer-verified historical interludes; no paid model calls."""
import json
import re
from pathlib import Path

DATES = ('2026-12-29', '2026-12-30', '2026-12-31')
ROOT = Path(__file__).resolve().parent
CARDS = ROOT / 'producer_desk' / '2026-year-end-countdown.json'
LABELS = {
    DATES[0]: '2026 AI Countdown, Part 1 (#10–#6)',
    DATES[1]: '2026 AI Countdown, Part 2 (#5–#1)',
    DATES[2]: '2026 AI Year-End Special',
}
RANK = re.compile(r'\bNumber (ten|nine|eight|seven|six|five|four|three|two|one) on our countdown:', re.I)
WORDS = {'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10}
SEGMENT = re.compile(r'^\s*(?:###\s*)?SEGMENT\s+([1-5])\b', re.I | re.M)
FINALE = {
    2: [
        "ALEX: Our year-end scorecard starts with the things we can actually check. Google’s chemistry research, Claude for Healthcare and Gemini Four Neon made our ten.",
        "JAMIE: For me, usefulness beats the shiny launch. Give me one job I can check, and a way to spot a mistake.",
        "RUFUS: You have turned our awards ceremony into procurement. I couldn't be prouder.",
        "ALEX: One thing I would carry into January: in chemistry the result has to match evidence, in healthcare a person has to remain accountable, and in business the output still has to be worth what it costs.",
        "JAMIE: That's a genuinely useful way to compare very different tools. I want more time for patients and families, not another score on a slide."
    ],
    3: [
        "RUFUS: Our year-end scorecard continues: Claude Cowork, Google Search agents, the European transparency rules and Project Glasswing.",
        "JAMIE: That is a wild combination. The more useful an agent gets, the more I want a clear stop button.",
        "ALEX: If we disagree next year, let it be about a real decision, not some invented emergency.",
        "RUFUS: And if Jamie says just one more experiment, alert the catering department.",
        "ALEX: My prediction for 2027: we'll hear more arguments over who can approve what an agent does. Watch documented controls, not the claim that a system is autonomous.",
        "JAMIE: Mine is that we'll start measuring the work we didn't need to redo. If you can't compare the result against a real checklist, it is just a nice story."
    ],
    4: [
        "ALEX: Our year-end scorecard ends with Nvidia Vera Rubin, OpenAI’s DevDay agents and the GPT Six generation. Those were our top three, and Rufus still disputes the order.",
        "RUFUS: I do. Respectfully, which is my most irritating kind of disagreement.",
        "JAMIE: You know what? That's my favourite thing about doing this with you two. I can change my mind, and you make me explain why.",
        "RUFUS: My prediction is that the bill becomes a bigger part of the AI conversation. Look for actual operating cost per useful task, not merely the size of a data centre or a model. I should be delighted to be wrong.",
        "ALEX: And our listeners deserve exactly that. Here's to asking better questions next year."
    ],
}
NEW_YEAR_CLOSE = [
    "JAMIE: Before the year turns, let's count it down together.",
    "ALEX: Three.",
    "JAMIE: Two.",
    "RUFUS: One.",
    "ALEX: Happy New Year, from all of us at The AI Edge.",
    "RUFUS: Jamie, Alex, here's to another year of being wrong in interesting ways.",
    "JAMIE: And here's to you listening. Thank you for making us part of your day."
]

def rank_in(text):
    m = RANK.search(text or '')
    return WORDS[m[1].lower()] if m else None

def cards():
    return {s['rank']:s for s in json.loads(CARDS.read_text())['stories']}

def expected(date):
    return [10,9,8,7,6] if date == DATES[0] else ([5,4,3,2,1] if date == DATES[1] else [])

def audit(script, date):
    if date not in DATES:
        return {}
    ranks = [WORDS[m[1].lower()] for m in RANK.finditer(script)]
    expected_ranks = expected(date)
    is_finale = date == DATES[2]
    # Only promise a full countdown if the exact verified announcements survive.
    expected_lines = [line.split(': ',1)[1] for number in expected_ranks for line in cards()[number]['dialogue']]
    if is_finale:
        expected_lines = [line.split(': ',1)[1] for block in FINALE.values() for line in block] + [line.split(': ',1)[1] for line in NEW_YEAR_CLOSE]
    def normalized(text):
        return ' '.join(re.findall(r"\w+", text.casefold()))
    rendered = normalized(script)
    missing = [line for line in expected_lines if normalized(line) not in rendered]
    valid = ranks == expected_ranks and not missing
    return {'date':date,'expected_ranks':expected_ranks,'observed_ranks':ranks,
            'historical_dialogue_retained':valid,'missing_lines':missing,
            'source_cards':[{'rank':n,'date':cards()[n]['date'],'source':cards()[n]['source']} for n in expected_ranks or list(range(10,0,-1))],
            'basis':'Exact scripted historical lines; source links verified December 28; not audio listening evidence.'}

def insert(script, date):
    """Insert only in the three news blocks, before the separate Jamie feature.
    Recovery already containing the full interludes is left byte-for-byte alone."""
    if date not in DATES or audit(script,date).get('historical_dialogue_retained'):
        return script
    # Never add a second copy to a partial checkpoint; review it separately.
    if RANK.search(script) or 'Our year-end scorecard' in script:
        return script
    matches = list(SEGMENT.finditer(script))
    if [int(m[1]) for m in matches] != [1,2,3,4,5]:
        return script
    if date == DATES[2]:
        blocks = FINALE
    else:
        plan = expected(date)
        c = cards()
        blocks = {2:c[plan[0]]['dialogue']+c[plan[1]]['dialogue'],
                  3:c[plan[2]]['dialogue']+c[plan[3]]['dialogue'],4:c[plan[4]]['dialogue']}
    # Insert in reverse order to keep the original character offsets.
    for n in (4,3,2):
        end = matches[n].start()
        script = script[:end].rstrip()+'\n\n'+'\n'.join(blocks[n])+'\n\n'+script[end:]
    if date == DATES[2]:
        close = re.search(r"^ALEX: Today[’']s question for you:", script, re.M)
        if not close:
            close = re.search(r"^ALEX: What changed\. Who wins\.", script, re.M)
        end = close.start() if close else len(script)
        script = script[:end].rstrip()+'\n\n'+'\n'.join(NEW_YEAR_CLOSE)+'\n\n'+script[end:]
    return script
