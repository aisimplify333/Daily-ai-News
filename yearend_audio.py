"""Year-end-only effects; separate from speech TTS. No paid calls in daily assembly."""
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from yearend_countdown import DATES

ROOT = Path(__file__).resolve().parent / 'specialty_audio' / 'yearend_2026'
SFX = {
    'rank': (2.0, 'Clean stylish broadcast countdown effect, three clearly separated mechanical clock ticks rising in pitch, then a crisp short synthetic impact. No voice, numbers, crowd, recognizable tune, or background music. Dry and compact, suitable before a podcast host announces a rank.'),
    'midnight': (4.0, 'Original festive New Year clock striking midnight: three quick accelerating clock ticks, a warm clock chime and a brief glittering confetti pop, clean decay. No spoken countdown, crowd, vocals or recognizable tune. Polished celebratory radio effect.')
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def measure(path):
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(path),'-f','null','-'],check=True,timeout=30)
    dur=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(path)],timeout=15))
    if not .5 <= dur <= 15:
        raise ValueError('unexpected duration')
    return dur

def build_sfx(root=ROOT):
    """One bounded, owner-approved effects package. Never retry an API call."""
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    manifest=root/'elevenlabs.json'
    if manifest.exists():
        print('Year-end effects receipt already exists; no new requests.')
        return
    key=os.environ.get('AI_EDGE_PODCAST_ELEVENLABS','').strip()
    result={'provider':'ElevenLabs','model':'eleven_text_to_sound_v3',
            'basis':'provider response / full decode / SHA-256; not listening review',
            'assets':{},'attempts':{},'status':'key_unavailable' if not key else 'attempted'}
    # Receipt is written before each paid request, including timeouts.
    def save():
        manifest.write_text(json.dumps(result,indent=2)+'\n')
    save()
    if not key:
        print('Existing ElevenLabs credential unavailable; no paid request.')
        return
    for name,(seconds,prompt) in SFX.items():
        path=root/(name+'.mp3')
        if path.exists():
            # Never replace any already-rendered take.
            try:
                result['assets'][name]={'file':path.name,'sha256':sha(path),'seconds':measure(path)}
                result['attempts'][name]='preserved_existing'
            except Exception:
                result['attempts'][name]='existing_unverified_preserved'
            save(); continue
        result['attempts'][name]='request_started';save()
        try:
            body=json.dumps({'text':prompt,'model_id':'eleven_text_to_sound_v3','duration_seconds':seconds,'loop':False,'prompt_influence':.55}).encode()
            req=urllib.request.Request('https://api.elevenlabs.io/v1/sound-generation?output_format=mp3_44100_128',data=body,
                                      headers={'xi-api-key':key,'Content-Type':'application/json','Accept':'audio/mpeg'},method='POST')
            with urllib.request.urlopen(req,timeout=45) as response:
                take=response.read(2_000_000)
            path.write_bytes(take)
            duration=measure(path)
            if abs(duration-seconds)>.5:
                raise ValueError('duration mismatch')
            result['assets'][name]={'file':path.name,'sha256':sha(path),'seconds':duration}
            result['attempts'][name]='decoded'
        except Exception as exc:
            # Never log request headers, response body or key; do not retry or overwrite.
            result['attempts'][name]='failed_'+type(exc).__name__
            print(f'{name}: unavailable ({type(exc).__name__}); existing show audio retained.')
            save()
            break
        save()
    result['status']='complete' if len(result['assets'])==len(SFX) else 'partial_or_unavailable'
    save()

def prepare(date,name,destination,audit,root=ROOT):
    """Optional, hash-verified, measured cue between speech turns. No API access."""
    if date not in DATES: return None
    root=Path(root)
    audit.update(applied=False,requested_asset=name,reason='yearend_asset_unavailable')
    try:
        if name in ('intro','celebration'):
            row=json.loads((root/'music.json').read_text());provider=row['provider']
        elif name in SFX:
            manifest=json.loads((root/'elevenlabs.json').read_text())
            row=manifest['assets'][name];provider=manifest['provider']
        else: return None
        if Path(row['file']).name!=row['file']: return None
        path=root/row['file']
        if sha(path)!=row['sha256']:
            audit['reason']='yearend_hash_mismatch';return None
        if abs(measure(path)-row['seconds'])>.15:
            audit['reason']='yearend_duration_mismatch';return None
        # Cap both RMS and peaks; stand-alone cues do not mask any speech.
        limit=2.8 if name=='intro' else row['seconds']
        check=subprocess.run(['ffmpeg','-hide_banner','-i',str(path),'-t',str(limit),'-af','volumedetect','-f','null','-'],
                             capture_output=True,text=True,check=True,timeout=20).stderr
        mean=re.search(r'mean_volume:\s*([-\d.]+) dB',check)
        peak=re.search(r'max_volume:\s*([-\d.]+) dB',check)
        if not mean or not peak or float(mean[1]) < -50:
            audit['reason']='yearend_non_speech_cue_silent';return None
        gain=min(-24-float(mean[1]),-5-float(peak[1]),15)
        dest=Path(destination)
        fade=min(.25,limit/4)
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(path),'-t',str(limit),'-af',
                        f'volume={gain}dB,afade=t=out:st={max(0,limit-fade)}:d={fade}',
                        '-ar','44100','-codec:a','libmp3lame','-b:a','192k',str(dest)],check=True,timeout=25)
        audit.update(applied=True,reason='yearend_cue_inserted',asset=path.name,provider=provider,
                     sha256=row['sha256'],duration_seconds=measure(dest),placement='between speech turns',
                     gain_db=round(gain,2))
        return dest
    except Exception as exc:
        audit['reason']='yearend_cue_unavailable_'+type(exc).__name__
        return None

if __name__=='__main__':
    if sys.argv[1:] != ['--build-once']:
        raise SystemExit('Use --build-once only in the authorized effects-only job')
    build_sfx()
