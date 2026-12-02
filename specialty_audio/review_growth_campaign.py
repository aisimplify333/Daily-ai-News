"""Automated review only; do not represent as human listening or publication."""
import hashlib
import json
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from google import genai
from google.genai import types
from pydub import AudioSegment

root=Path('growth/launch_100/media')
manifest=json.loads((root/'manifest.json').read_text())
spec=json.loads(Path('growth/launch_100/campaign.json').read_text())
client=genai.Client(api_key=os.environ['GEMINI_API_KEY'])
results={}
for name, output in manifest['outputs'].items():
    scene=name.removesuffix('_podcast')
    path=root/(name+'.mp3')
    text='\n'.join(t[0]+': '+t[2] for t in spec['scenes'][scene]['turns']+[spec['endings']['podcast']])
    prompt='Listen to this promotional audio and compare with the exact script. Check missing or extra words, pronunciation, speaker clarity, intelligibility over music, natural responsive banter and whether the final CTA is complete. Return JSON {"pass":true/false,"observations":"specific audible evidence","issues":[]}. Fail if audio cannot be evaluated. This is automated review, not human approval. Script:\n'+text
    response=client.models.generate_content(model='gemini-3.1-flash-lite',contents=[types.Part.from_text(text=prompt),types.Part.from_bytes(data=path.read_bytes(),mime_type='audio/mpeg')],config=types.GenerateContentConfig(response_mime_type='application/json',temperature=0.2))
    result=json.loads(response.text)
    if type(result.get('pass')) is not bool or not result.get('observations'):
        raise RuntimeError('Incomplete review')
    result['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    clip=AudioSegment.from_file(path)
    result['duration_seconds']=len(clip)/1000
    result['sample_peak_dbfs']=clip.max_dBFS
    results[name]=result
    (root/'audio_review.json').write_text(json.dumps({'basis':'automated audio model plus decoded measurements; not human listening','results':results},indent=2)+'\n')
    output['review']='automated_pass' if result['pass'] else 'needs_repair'
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
manifest['listening_review']='automated_pass' if all(x['pass'] for x in results.values()) else 'needs_repair'
(root/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
