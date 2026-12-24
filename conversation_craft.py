"""Shared conversation brief and advisory, line-addressable craft diagnostics.

No generation, deletion, scoring, provider calls or publication decisions here.
Evidence flags tell the existing editor where to look; they do not certify quality.
"""
import hashlib
import re

CONVERSATION_DIRECTION = """
CONVERSATION UPGRADE — DECEMBER 7:
Make listeners want this cast's interpretation even when they know the headline.
Alex wants an answer worth acting on and follows a surprising answer before moving
on. Jamie champions useful possibilities and resists friction that keeps people
from benefiting. Rufus follows incentives and who bears the consequences, and can
admire an elegant solution. These are motives, not assigned sides or fixed moods.
Give opinions reasons: what would you choose, why, and what evidence would change
your mind? Label interpretation naturally; do not turn convictions into reported facts.
Pursue the strongest answer with a specific follow-up. Do not cut off an interesting
connection merely to announce the next segment. Resolve or clearly leave open the
question, then move on; a host need not summarize a colleague's useful conclusion.
Let a complete explanation breathe. Short volleys, longer thoughts and quiet moments
can coexist. More room means deeper evidence and consequences, never repetitive recaps.
Humor grows from the claim and the friends' reactions. Never say 'I'll add a small
joke' or announce a witty remark. No mandatory sigh, laugh, fight or concession.
Keep factual caveats close to the claims they qualify, stated clearly once unless a
new claim needs them. Source retrieval dates and internal validation belong in notes.
One real documented result can anchor a discovery; otherwise use a documented
capability and label the example hypothetical. Never invent a test, a guest, a
customer result, personal experience or audience feedback. Actual practitioner
contributions require supplied attributable material and permission to use it.
Preserve the original cast identities, truthful sourcing and required navigation.
Leave the listener question, closing credit and single follow-and-share invitation to the assembler.
Target 24-27 minutes overall with substantive exchanges. The master must exceed 22 minutes.
""".strip()

PATTERNS = {
    'announced_joke': re.compile(r"\b(?:I['’]ll|let me|I will) (?:add|make|tell) (?:a |one )?(?:small |quick |little )?joke\b", re.I),
    'curiosity_cut_short': re.compile(r"\bkeep us out of (?:a |the )?(?:big )?theory\b|\b(?:no time|we haven['’]t time) to (?:explore|discuss)\b", re.I),
    'evidence_bookkeeping_spoken': re.compile(r"\b(?:I rechecked it on|source acceptance|retrieval date|the supplied reporting gives no location)\b", re.I),
    'generic_listener_question': re.compile(r"what (?:actually )?changes, who benefits, and what remains uncertain", re.I),
}


def diagnose(script):
    findings = []
    for number, line in enumerate((script or '').splitlines(), 1):
        if not re.match(r'^(ALEX|JAMIE|RUFUS):', line):
            continue
        for code, pattern in PATTERNS.items():
            if pattern.search(line):
                findings.append({'code': code, 'line': number, 'text': line,
                                 'action': 'Review in context; preserve facts and the adjacent reply.'})
    return {'basis': 'literal transcript patterns, not listening or audience measurement',
            'blocking': False, 'quality_score': None,
            'script_sha256': hashlib.sha256((script or '').encode()).hexdigest(),
            'findings': findings}
