"""Owner's December 11 production requirements, shared by normal and recovery paths."""
import re

EFFECTIVE_DATE = '2026-12-11'
MIN_SECONDS = 22 * 60
MIN_SPOKEN_WORDS = 3900


def spoken_words(script):
    return sum(len(body.split()) for body in re.findall(r'^(?:ALEX|JAMIE|RUFUS):\s*(.*)$', script, re.M))


def require_duration(seconds, date):
    if date >= EFFECTIVE_DATE and seconds <= MIN_SECONDS:
        raise RuntimeError('Episode must exceed 22 minutes. Preserve the master and add substantive content; no padding or time stretching.')


def require_script(script, date, *, enforce_word_floor=True):
    if date < EFFECTIVE_DATE:
        return
    from jamie_transformation import status
    if not status(script)['pass']:
        raise RuntimeError("Jamie feature is required; preserve core for targeted recovery.")
    if enforce_word_floor and spoken_words(script) < MIN_SPOKEN_WORDS:
        raise RuntimeError('Insufficient substantive dialogue for the greater-than-22-minute edition; preserve script before TTS.')

    if date >= '2026-12-14':
        from conversation_overlap import eligible
        rows = []
        segment = 0
        for line in script.splitlines():
            header = re.match(r'^(?:###\s*)?SEGMENT\s+(\d+)', line)
            if header:
                segment = int(header[1])
            match = re.match(r'^(ALEX|JAMIE|RUFUS):\s*(.*)', line)
            if match:
                rows.append(dict(speaker=match[1], text=match[2], segment=segment))
        selected, last = 0, -10
        for index, (left, right) in enumerate(zip(rows, rows[1:])):
            if index-last >= 8 and eligible(left, right):
                selected += 1
                last = index
        if selected < 3:
            raise RuntimeError('Need three spaced rhetorical cut-ins before TTS; preserve script for targeted dialogue repair.')
