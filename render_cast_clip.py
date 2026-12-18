"""Render an approved, continuous master excerpt with speaker portraits and captions.

No new voices, synthetic interview footage, or generative API calls.
"""
import argparse
import json
from pathlib import Path
import subprocess
import textwrap


def run(*args):
    subprocess.run(list(map(str, args)), check=True, capture_output=True)


def stamp(value):
    ms = round(value * 1000)
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}'


CLIP_REMINDERS = {
    "spotify": "FOLLOW THE AI EDGE",
    "youtube": "LIKE AND SUBSCRIBE",
    "social": "LIKE AND FOLLOW",
}


def footer_filter(duration, platform="spotify"):
    """Switch the existing footer during the final four seconds of the excerpt."""
    switch = max(0, duration - 4)
    style = ":fontcolor=0x62EFFF:fontsize=36:x=(w-tw)/2:y=1618"
    return (
        f"drawtext=text='THE AI EDGE    /    WEEKDAYS'{style}:enable='lt(t,{switch:.3f})',"
        f"drawtext=text='{CLIP_REMINDERS[platform]}'{style}:enable='gte(t,{switch:.3f})'"
    )


def render(master, spec_path, portraits, output, platform="spotify"):
    spec = json.loads(Path(spec_path).read_text())
    from cast_handoff import digest
    master_hash = digest(Path(master))
    if spec.get('audio_sha256') and master_hash != spec['audio_sha256']:
        raise ValueError('Clip timing belongs to a different master')
    rows = spec['turns']
    start, end = spec['start'], spec['end']
    if not rows or not 15 <= end-start <= 60:
        raise ValueError('Expected a reviewed 15-60 second excerpt')
    if rows[-1]['text'].rstrip().endswith('?'):
        raise ValueError('Do not end a promo on an unanswered question')
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=True)
    captions = ['WEBVTT', '']
    for row in rows:
        words = row['text'].split()
        groups = [words[i:i+8] for i in range(0,len(words),8)]
        for i, group in enumerate(groups):
            a = row['start']-start+(row['end']-row['start'])*i/len(groups)
            b = row['start']-start+(row['end']-row['start'])*(i+1)/len(groups)
            captions += [f'{stamp(a)} --> {stamp(b)}', '\n'.join(textwrap.wrap(row['speaker']+': '+' '.join(group), 34)), '']
    (out/'captions.vtt').write_text('\n'.join(captions))
    parts=[]
    for i,row in enumerate(rows):
        duration=(rows[i+1]['start'] if i+1<len(rows) else end)-row['start']
        asset=Path(portraits)/f"{row['speaker'].lower()}_master.png"
        part=out/f'part_{i}.mp4'; parts.append(part)
        filt="scale=1080:860:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(1536-ih)/2:color=0x070D21,setsar=1"
        run('ffmpeg','-y','-v','error','-loop','1','-i',asset,'-t',duration,'-vf',filt,'-an','-r','25','-c:v','libx264','-preset','fast','-crf','24','-pix_fmt','yuv420p',part)
    (out/'parts.txt').write_text(''.join(f"file '{p.name}'\n" for p in parts))
    run('ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',out/'parts.txt','-c','copy',out/'silent.mp4')
    heading = spec.get('display_heading', 'THE AI EDGE | Useful AI, lively debate')
    (out/'heading.txt').write_text('\n'.join(textwrap.wrap(heading, 32)))
    header="drawtext=textfile="+str(out/'heading.txt')+":fontcolor=white:fontsize=48:x=(w-tw)/2:y=205:line_spacing=10"
    footer=footer_filter(end-start, platform)
    filt=header+','+footer+",subtitles="+str(out/'captions.vtt')+":force_style='FontName=DejaVu Sans,FontSize=10,MarginV=57,Outline=1,Alignment=2'"
    target=out/'cast_clip.mp4'
    run('ffmpeg','-y','-v','error','-i',out/'silent.mp4','-ss',start,'-i',Path(master).resolve(),'-t',end-start,'-map','0:v','-map','1:a','-vf',filt,'-c:v','libx264','-crf','23','-preset','fast','-c:a','aac','-b:a','192k','-movflags','+faststart',target)
    run('ffmpeg','-v','error','-xerror','-i',target,'-map','0:v:0','-map','0:a:0','-f','null','-')
    (out/'review.json').write_text(json.dumps({'audio_sha256': master_hash, 'clip_sha256': digest(target),'footer_reminder':CLIP_REMINDERS[platform], 'source_start':start,'source_end':end,'duration':end-start,'format':'1080x1920 portrait cuts; not lip-synced video','caption_timing':'measured turns, estimated word groups','publication':'not_uploaded_to_spotify','editorial_selection':'continuous excerpt selected for editorial review; native posting requires separate checks'},indent=2))
    print(target)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('master');p.add_argument('spec');p.add_argument('portraits');p.add_argument('output')
    p.add_argument('--platform', choices=CLIP_REMINDERS, default='spotify')
    a=p.parse_args();render(a.master,a.spec,a.portraits,a.output,a.platform)
