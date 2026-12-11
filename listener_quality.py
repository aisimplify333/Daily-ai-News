"""Conservative pre-recording cleanup; never manufacture reporting or trim paid audio."""
import re


def clean(script):
    lines = script.splitlines()
    # Remove a repeated adjacent sponsor question, preserving preceding analysis
    # and the explicit branded introduction in the second line.
    for i in range(1, len(lines)):
        a, b = lines[i-1], lines[i]
        if a.startswith('ALEX:') and b.startswith('ALEX:') and 'sponsor break' in b.lower():
            qa = re.search(r"Jamie, what's the difference[^?]*\?\s*$", a)
            qb = re.search(r"Jamie, what's the difference[^?]*\?\s*$", b)
            if qa and qb and qa[0].strip() == qb[0].strip():
                prefix = a[:qa.start()].rstrip()
                prefix = re.sub(r'\s*Sponsor break\.\s*$', '', prefix, flags=re.I)
                lines[i-1] = prefix if prefix != 'ALEX:' else ''
    result = '\n'.join(lines)
    # Remove the known duplicated show-name clause, never arbitrary branding.
    result = re.sub(r"(Welcome to The AI Edge\. I'm Alex, here with Jamie and Rufus), and this is The AI Edge\.",
                    r"\1.", result)

    # Known legacy extra feature: only excise with BOTH exact boundaries, in
    # segment 5, and only when the approved standalone feature already exists.
    if 'Jamie, show us the AI transformation.' in result and "That's Jamie's AI transformation." in result:
        closing = re.search(r'^(?:###\s*)?SEGMENT\s*5\b', result, re.M)
        if closing:
            head, tail = result[:closing.start()], result[closing.start():]
            tail = re.sub(r"^ALEX: Right, Jamie has been looking at something specific\. Set it up\.\n.*?(?=^ALEX: Today[’']s question for you:)", '', tail, flags=re.M | re.S)
            tail = re.sub(r"^JAMIE: Okay\. My feature today, and I want to be specific about the setting before I explain what surprised me\.\n.*?(?=^ALEX: Today[’']s question for you:)", '', tail, flags=re.M | re.S)
            result = head + tail
    result = re.sub(r'^ALEX: Back to the wider story\.\n(?=ALEX: Back to the wider story)', '', result, flags=re.M)
    return result
