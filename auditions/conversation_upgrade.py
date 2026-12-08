"""Bounded illustrative audition with established cast voices; never publishes.

This hypothetical scene contains no news claims. It demonstrates a follow-up,
disagreement, a useful reframing and a payoff. A model audio review is explicitly
separate from human listening and never certifies that the show has improved.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gemini_cast_tts import render_wav

VOICES = {'ALEX': 'Charon', 'JAMIE': 'Sulafat', 'RUFUS': 'Iapetus'}
SCENE = [
    ('ALEX', 'curiosity', 'Imagine your AI assistant can move its memory to a different service. Would you take everything with you?'),
    ('JAMIE', 'delight', 'Absolutely. My preferences, the project history, the instructions I have explained six times. Let the next assistant start somewhere useful.'),
    ('RUFUS', 'dry_wit', 'Including the instructions you abandoned on the seventh attempt? A remarkably efficient way to transport a misunderstanding.'),
    ('JAMIE', 'pushback', 'Fine, let me choose what moves. But starting from nothing every time is a misunderstanding with a subscription.'),
    ('ALEX', 'curiosity', 'Wait, stay with that. You both want choice. Are you disagreeing about whether memory should move, or whether we can see what is in it?'),
    ('RUFUS', 'explainer', 'The second. In this hypothetical, show me the contents first. If it has mistaken an old idea for a current instruction, I want to correct that before packing the suitcase.'),
    ('JAMIE', 'warmth', 'Yes. That changes my answer. I want the useful history, with a chance to edit it. I do not need every abandoned version of a project following me around.'),
    ('RUFUS', 'dry_wit', 'A suitcase, rather than a small museum of regrettable decisions.'),
    ('ALEX', 'curiosity', 'Suppose a vendor shows you an export button tomorrow. What would you ask it to demonstrate?'),
    ('JAMIE', 'explainer', 'Use a made-up project. Show me what gets exported, what the other assistant actually receives, and whether I can remove an instruction. Then ask it a question that depends on the history.'),
    ('RUFUS', 'warmth', 'And check the answer against that history. Moving a file and carrying its meaning are different achievements. I would happily be impressed if it did both.'),
    ('ALEX', 'amused', 'So Jamie wants freedom to leave, Rufus wants to inspect the luggage, and I want to know whether it arrives. That is a demonstration I would watch.'),
    ('JAMIE', 'amused', 'Good. You can carry the suitcase.'),
    ('RUFUS', 'dry_wit', 'He did volunteer for the practical consequences.'),
]


def main():
    if os.getenv('GITHUB_RUN_ATTEMPT', '1') != '1':
        raise RuntimeError('Do not rerun paid audition; inspect preserved takes first.')
    from pydub import AudioSegment
    from google import genai
    from google.genai import types
    from review_rendered_episode import validate
    output = Path('auditions/conversation_output')
    output.mkdir(parents=True, exist_ok=True)
    transcript = '\n'.join(f'{speaker}: {text}' for speaker, _, text in SCENE)
    (output / 'transcript.txt').write_text('HYPOTHETICAL AUDITION — NOT NEWS\n\n' + transcript)
    model = os.getenv('GEMINI_TTS_MODEL', 'gemini-3.8-flash-tts')
    manifest = {'hypothetical': True, 'published': False, 'human_listened': False,
                'script_sha256': hashlib.sha256(transcript.encode()).hexdigest(),
                'voices': VOICES, 'model': model, 'takes': [], 'complete': False}
    receipt = output / 'manifest.json'
    combined = AudioSegment.silent(duration=0)
    for index, (speaker, mood, text) in enumerate(SCENE):
        target = output / f'take_{index:02d}_{speaker}.wav'
        previous = SCENE[index-1][2] if index else ''
        note = ('Requested mood: ' + mood + '. Answer the preceding thought, with room '
                'for the meaning to land. No forced laughter. Context only, never speak it: '
                + json.dumps(previous))
        row = {'index': index, 'speaker': speaker, 'voice': VOICES[speaker], 'mood': mood,
               'text': text, 'file': target.name}
        manifest['takes'].append(row)
        receipt.write_text(json.dumps(manifest, indent=2))
        try:
            render_wav(text, speaker, mood, VOICES[speaker], model, note, target, os.environ['GEMINI_API_KEY'])
        except Exception as exc:
            row['error_type'] = type(exc).__name__
            receipt.write_text(json.dumps(manifest, indent=2))
            raise
        clip = AudioSegment.from_file(target)
        row.update(duration_seconds=len(clip)/1000, sha256=hashlib.sha256(target.read_bytes()).hexdigest())
        combined += clip + AudioSegment.silent(duration=160)
        receipt.write_text(json.dumps(manifest, indent=2))
        print(f'Preserved take {index+1}/{len(SCENE)}: {speaker}', flush=True)
    master = output / 'conversation_preview.mp3'
    combined.export(master, format='mp3', bitrate='192k').close()
    manifest.update(complete=True, duration_seconds=len(combined)/1000,
                    audio_sha256=hashlib.sha256(master.read_bytes()).hexdigest())
    receipt.write_text(json.dumps(manifest, indent=2))
    # One bounded audio evaluation; failure cannot discard the completed preview.
    report = {'basis': 'automated review of rendered audition, not human approval',
              'human_listened': False, 'complete': False, 'audio_sha256': manifest['audio_sha256']}
    try:
        client = genai.Client(api_key=os.environ['GEMINI_API_KEY'])
        prompt = '''Listen to this illustrative three-host synthetic podcast audition.
Evaluate actual audio, not the script intentions. Are replies responsive, are words
clear, and does the exchange vary naturally without forced laughter or shouting?
Do not infer real people or a real studio. Return JSON audio_evaluated:boolean,
scores:{intelligibility:1-5,natural_delivery:1-5,cast_connection:1-5,pacing:1-5},
observations:[{seconds:number,description:string}], defects:[{seconds:number,description:string}].
Use specific audible evidence and timestamps within the clip; empty defects allowed.
Do not judge factual news accuracy: the scene is explicitly hypothetical.
'''
        response = client.models.generate_content(model='gemini-3.1-flash-lite',
            contents=[types.Part.from_text(text=prompt), types.Part.from_bytes(data=master.read_bytes(), mime_type='audio/mpeg')],
            config=types.GenerateContentConfig(response_mime_type='application/json', temperature=0.2, max_output_tokens=2500))
        report.update(validate(json.loads(response.text), len(combined)/1000), complete=True)
    except Exception as exc:
        report['error_type'] = type(exc).__name__
    (output / 'audio_review.json').write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
