"""Gemini 3.8 delivery: separate acting from verbatim text; bounded requests."""
import base64
import json
import os
import re
import threading
import time
import requests

_lock = threading.Lock()
_last_call = 0.0

class GeminiTTSHTTPError(RuntimeError):
    def __init__(self, response):
        self.status_code = response.status_code
        self.retry_after = 0.0
        self.quota_ids = []
        try:
            error = response.json().get('error', {})
            for detail in error.get('details', []):
                if detail.get('@type', '').endswith('RetryInfo'):
                    self.retry_after = max(self.retry_after, float(detail.get('retryDelay', '0s').rstrip('s')))
                if detail.get('@type', '').endswith('QuotaFailure'):
                    for violation in detail.get('violations', []):
                        # Keep metric identifiers, never project IDs, raw messages or credentials.
                        value = violation.get('quotaId', '')
                        if re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,180}', value):
                            self.quota_ids.append(value)
        except (ValueError, TypeError, AttributeError):
            pass
        try:
            self.retry_after = max(self.retry_after, float(response.headers.get('Retry-After', '0')))
        except (ValueError, TypeError, AttributeError):
            pass
        self.daily_exhausted = any('perday' in q.lower() for q in self.quota_ids)
        self.retryable = self.status_code in (429, 500, 502, 503, 504) and not self.daily_exhausted
        super().__init__('Gemini TTS ' + json.dumps({
            'http_status': self.status_code, 'quota_ids': self.quota_ids,
            'retry_after_seconds': self.retry_after, 'daily_exhausted': self.daily_exhausted}))


def cast_range(speaker, mood):
    """Playable contrast for the selected mood; retain each host's identity."""
    choices = {
        'JAMIE': {
            'delight': 'Let the useful discovery spark a bright, quick onset and a wider pitch arc; then settle into a confident explanation. Smile through the payoff.',
            'interruption': 'A quick decisive entrance, as if catching the weak premise before it runs away. Keep every word clear, then ease into the reply.',
            'pressure': 'A firm lower-register question with one pointed emphasis; avoid a cheerful upward lilt on every sentence.',
            'warmth': 'A relaxed, lower-energy smile and generous conversational phrasing; distinct from excited discovery.',
            'explainer': 'Unhurried conversational clarity. Give the key action one stress, pause naturally between steps, and avoid a uniform tutorial cadence.',
            'pushback': 'Drop the smile for a crisp, lower, decisive objection. Stress the disputed assumption, then open into an engaged answer rather than staying combative.',
            'disbelief': 'A brief caught breath and incredulous lift, followed by a pointed, grounded question. Sound personally surprised, not theatrical throughout.',
            'amused': 'Let amusement briefly break your composure, then recover into the comeback with a smile. Keep the joke conversational, not a performed punchline.',
            'concern': 'Let brightness fall away. Use a warmer lower register, slower phrasing and a sincere ending; no smile on the serious consequence.',
            'concession': 'Release the competitive edge with a small natural breath. Sound genuinely won over, warm and thoughtful rather than defeated.',
            'curiosity': 'Lean forward vocally: a light, quick question with genuine uncertainty, then leave room for the answer.',
        },
        'RUFUS': {
            'delight': 'Let reserved composure briefly crack into real enthusiasm: brighter resonance and a quicker phrase, followed by precise explanation. You can be impressed.',
            'interruption': 'A brisk, clipped British entrance with alert energy; do not drawl. Make the challenge precise, then relax.',
            'pressure': 'Sharpen a single question with an incredulous lift, then settle; retain the English accent and restrained volume.',
            'warmth': 'Let the formal edge soften into candid warmth. A generous lower-energy response, without the usual ironic sting.',
            'explainer': 'Use precise but engaged British phrasing with varied stress. Open out the useful insight rather than reciting it dryly.',
            'pushback': 'A crisp, brisk British objection with sharper consonants and one decisive stress. Then ease back into the argument; do not remain in a flat dry register.',
            'disbelief': 'Allow an earned exasperated exhale and a clipped incredulous question, then recover your composure. Comic indignation, not anger or a caricature.',
            'amused': 'Let a restrained chuckle or smile briefly escape when cued. Land the comeback quietly, with affectionate mischief.',
            'dry_wit': 'Hold a tiny anticipatory beat before the decisive comic phrase, land it understated, and leave the joke alone. Precise rather than sleepy.',
            'concern': 'Set the irony aside completely. Warm the resonance, slow the conclusion and sound sincerely affected by the human stakes.',
            'concession': 'Soften the clipped formality into a candid, generous admission. Let the listener hear that your view just changed.',
            'curiosity': 'Lift out of the dry register into alert interest. Ask because the answer might surprise you, not to deliver a rhetorical put-down.',
        },
    }
    return choices.get(speaker, {}).get(mood, '')

def payload(text, speaker, mood, voice, note):
    persona = {
        'JAMIE': 'Adult American female co-host, warm, quick-witted and opinionated. You respect Alex and Rufus and enjoy teasing them as equals. React to their thought rather than reading a speech. Let a discovery lift your pitch and tempo briefly, let skepticism sharpen one phrase, then soften into a sincere human payoff. Underplay sarcasm with a smile; never constant excitement, breathless delivery or a promotional voice. Keep the American accent even when delivering dry wit.',
        'ALEX': 'American male host with the established resonant lower register. Relaxed, inquisitive and informal, talking with two longtime friends. Follow the thought with interest, allow surprise and playful disbelief, and let a question sound genuinely curious. Natural varied pace; never a solemn announcer or constant interrogator.',
        'RUFUS': 'Distinct contemporary southern English male voice with consistent non-rhotic British pronunciation. Lighter, drier mid-register than the American bass of Alex; precise consonants and clipped sentence endings. Use brisk conversational phrasing, no languid drawl or lowered announcer register. Underplay dry wit: let the final word land, without explaining the joke. Affectionate mock formality, occasional genuine warmth. Keep this English accent in every sentence, including laughter and serious facts.',
    }.get(speaker, 'Warm conversational co-host.')
    sponsor = 'the ledger' in text.lower() or 't-h-e-l-e-d-g-r' in text.lower()
    spoken = text
    explicit_laugh = re.match(r'^(?:ha|hah|heh)[.!]+\s*', text, re.I)
    if mood == 'amused' and explicit_laugh and not sponsor:
        spoken = '<laugh> ' + text[explicit_laugh.end():]
    persona += (' Respond to a longtime friend in an ongoing exchange. Vary emphasis and pace within the line '
                'as its meaning changes; keep short reactions quick and serious conclusions grounded. '
                'A brief laugh only when explicitly cued, then recover into clear speech. '
                'Keep the established vocal identity; avoid constant intensity or a sales cadence.')
    if speaker == 'JAMIE':
        note = note.replace('British wit', 'American conversational wit')
    style = persona + ' ' + ( 'Sincere, clear sponsor read; no laughter.' if sponsor else note + ' ' + cast_range(speaker, mood))
    return {'contents': [{'role': 'user', 'parts': [{'text': spoken, 'speech_metadata': {'style': style}}]}],
            'generationConfig': {'responseModalities': ['AUDIO'],
                                 'speechConfig': {'voiceConfig': {'voice': voice}}}}

def render_wav(text, speaker, mood, voice, model, note, path, api_key):
    global _last_call
    # Production callers are sequential, but keep pacing safe if that changes.
    with _lock:
        gap = max(0, float(os.getenv('GEMINI_TTS_MIN_INTERVAL', '20')) - (time.monotonic()-_last_call))
        time.sleep(gap)
        _last_call = time.monotonic()
        response = requests.post(
            f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
            headers={'x-goog-api-key': api_key},
            json=payload(text, speaker, mood, voice, note), timeout=(10, 180))
    if not response.ok:
        raise GeminiTTSHTTPError(response)
    parts = response.json()['candidates'][0]['content']['parts']
    inline = next(p['inlineData'] for p in parts if 'inlineData' in p)
    audio = base64.b64decode(inline['data'])
    if len(audio) < 500 or audio[:4] != b'RIFF' or audio[8:12] != b'WAVE':
        raise RuntimeError('Gemini 3.8 did not return a valid WAV container')
    path.write_bytes(audio)
