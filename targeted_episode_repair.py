"""Hash-bound spoken-section repairs; preserve untouched master intervals and all takes."""
import argparse
import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import xml.etree.ElementTree as ET
from email.utils import format_datetime
from pydub import AudioSegment


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_plan(plan, timeline):
    renewed = (plan.get('date')=='2026-12-14' and plan.get('cycle') in (3,4,5)
               and plan.get('owner_authorization')=='Please produce the highly polished episode')
    if plan['cycle'] not in (1, 2) and not renewed:
        raise ValueError('At most two targeted cycles')
    rows = timeline['rows']
    last = -1
    for block in plan['repairs']:
        a,b = block['first_row'],block['last_row']
        if not last < a <= b < len(rows):
            raise ValueError('Repair blocks must be disjoint and ordered')
        selected=rows[a:b+1]
        if any(r['kind']!='speech' for r in selected):
            raise ValueError('Preserve original music, transitions and segment markers')
        if [r['text'] for r in selected] != block['expected_texts']:
            raise ValueError('Repair text does not match the preserved source')
        start,end=selected[0]['start'],selected[-1]['end']
        if any(r.get('overlap_mix') for r in selected):
            raise ValueError('Preserve already measured overlap pairs')
        if any(r['kind']=='speech' and i not in range(a,b+1) and r['start']<end and r['end']>start
               for i,r in enumerate(rows)):
            raise ValueError('Repair would clip another speaker')
        deleting=block.get('operation')=='delete' and bool(block.get('reason'))
        if (not block['turns'] and not deleting) or any(t['speaker'] not in ('ALEX','JAMIE','RUFUS') or not t['text'].strip() for t in block['turns']):
            raise ValueError('Invalid replacement dialogue')
        last=b


def transcript(rows, title, date):
    lines=[title,date,'']
    for row in rows:
        if row['kind']=='segment': lines.append('\nSEGMENT '+str(row['segment']))
        elif row['kind']=='speech': lines.append(row['speaker']+': '+row['text'])
    return '\n'.join(lines)+'\n'


def preview_rows(plan, timeline):
    result=[]; cursor=0
    for block in plan['repairs']:
        a,b=block['first_row'],block['last_row']
        result.extend(copy.deepcopy(timeline['rows'][cursor:a]))
        result.extend(dict(t,kind='speech',segment=timeline['rows'][a]['segment']) for t in block['turns'])
        cursor=b+1
    result.extend(copy.deepcopy(timeline['rows'][cursor:]))
    return result


def render_turn(turn, previous, reference, cache):
    from gemini_cast_tts import render_wav
    voices={'ALEX':'Charon','JAMIE':'Sulafat','RUFUS':'Iapetus'}
    model=os.getenv('GEMINI_TTS_MODEL','gemini-3.8-flash-tts')
    note=('Respond to this preceding thought, which is context and never spoken: '+json.dumps(previous)+
          '. Preserve the exact transcript. A quick meaningful challenge may be crisp; a concession should soften. '+
          'Do not read stage directions, shout, or force a laugh.')
    note += ' ' + turn.get('direction','')
    key=hashlib.sha256(json.dumps([turn,previous,model,voices[turn['speaker']]],sort_keys=True).encode()).hexdigest()
    wav=cache/(key+'.wav')
    if not wav.exists():
        for attempt in range(2):
            try:
                render_wav(turn['text'],turn['speaker'],turn.get('mood','curiosity'),voices[turn['speaker']],model,note,wav,os.environ['GEMINI_API_KEY'])
                break
            except Exception as error:
                if attempt or getattr(error,'retryable',True) is False: raise
                delay=max(30,getattr(error,'retry_after',0))
                if delay>180: raise
                time.sleep(delay)
    audio=AudioSegment.from_file(wav).set_frame_rate(48000).set_channels(2)
    if not audio.rms or len(audio)<150: raise ValueError('Empty replacement take')
    from pydub.silence import detect_leading_silence
    head=max(0,detect_leading_silence(audio,silence_threshold=-48,chunk_size=5)-60)
    tail=max(0,detect_leading_silence(audio.reverse(),silence_threshold=-48,chunk_size=5)-60)
    audio=audio[head:len(audio)-tail] if tail else audio[head:]
    # Match adjacent retained dialogue level without changing playback speed.
    audio=audio.apply_gain(min(-16,reference.dBFS)-audio.dBFS)
    if audio.max_dBFS>-1.5: audio=audio.apply_gain(-1.5-audio.max_dBFS)
    design={}
    if turn.get('welcome_music'):
        from specialty_audio.mixer import mix_welcome_music
        raw=cache/(key+'.mp3'); audio.export(raw,format='mp3',bitrate='192k')
        mixed=mix_welcome_music(raw,cache/(key+'-welcome.mp3'),audit=design)
        if not mixed: raise ValueError('Approved welcome music could not be restored')
        audio=AudioSegment.from_file(mixed).set_frame_rate(48000).set_channels(2)
    if turn.get('atmosphere'):
        from specialty_audio.mixer import mix_reviewed_bed
        raw=cache/(key+'.mp3'); audio.export(raw,format='mp3',bitrate='192k')
        mixed=mix_reviewed_bed(raw,cache/(key+'-bed.mp3'),turn['text'],audit=design)
        if not mixed: raise ValueError('Approved imagined-location atmosphere could not be mixed')
        audio=AudioSegment.from_file(mixed).set_frame_rate(48000).set_channels(2)
    return audio,design,digest(wav)


def assemble(source, timeline, plan, render):
    rows=timeline['rows']; output=AudioSegment.empty(); result=[]; cursor_ms=0; cursor_row=0; changes=[]
    for block in plan['repairs']:
        a,b=block['first_row'],block['last_row']; start=round(rows[a]['start']*1000);end=round(rows[b]['end']*1000)
        shift=(len(output)-cursor_ms)/1000
        for old in rows[cursor_row:a]:
            r=copy.deepcopy(old);r['start']=round(r['start']+shift,3);r['end']=round(r['end']+shift,3);result.append(r)
        output+=source[cursor_ms:start]
        new_start=len(output)/1000
        previous=next((x['speaker']+': '+x['text'] for x in reversed(result) if x['kind']=='speech'),'')
        for n,turn in enumerate(block['turns']):
            audio,design,take_hash=render(turn,previous,source[start:end])
            begin=len(output)/1000;output+=audio
            result.append(dict(kind='speech',segment=rows[a]['segment'],speaker=turn['speaker'],text=turn['text'],
                start=round(begin,3),end=round(len(output)/1000,3),performance_mood=turn.get('mood','curiosity'),
                speed=1.0,tempo_factor=1.0,sound_design=design,targeted_repair_cycle=plan['cycle'],source_take_sha256=take_hash))
            previous=turn['speaker']+': '+turn['text']
            if n+1<len(block['turns']):
                pause=int(turn.get('pause_after_ms',85))
                if not 40<=pause<=280: raise ValueError('Conversation pause out of bounds')
                output+=AudioSegment.silent(duration=pause,frame_rate=48000).set_channels(2)
        changes.append(dict(first_row=a,last_row=b,old_start=start/1000,old_end=end/1000,new_start=new_start,new_end=len(output)/1000))
        cursor_ms=end;cursor_row=b+1
    shift=(len(output)-cursor_ms)/1000
    for old in rows[cursor_row:]:
        r=copy.deepcopy(old);r['start']=round(r['start']+shift,3);r['end']=round(r['end']+shift,3);result.append(r)
    output+=source[cursor_ms:]
    return output,dict(duration_seconds=len(output)/1000,rows=result),changes


def apply_additional_overlaps(audio,timeline,plan):
    from conversation_overlap import mix_pair
    rows=copy.deepcopy(timeline['rows']);events=[]
    for spec in plan.get('additional_overlaps',[]):
        matches=[i for i,r in enumerate(rows[:-1]) if r.get('kind')=='speech' and r['text']==spec['left_text'] and rows[i+1].get('text')==spec['right_text']]
        if len(matches)!=1:raise ValueError('Additional overlap must match one adjacent pair')
        i=matches[0];left,right=rows[i:i+2]
        if left.get('overlap_mix') or right.get('overlap_mix') or left['segment']!=right['segment']:raise ValueError('Do not alter existing overlaps or cross segments')
        start=round(left['start']*1000);end=round(right['end']*1000)
        mixed=mix_pair(audio[start:round(left['end']*1000)],audio[round(right['start']*1000):end],spec['milliseconds'])
        if mixed is None:
            events.append(dict(spec,status='skipped_non_speech_edge'));continue
        combined,left_end,right_start,evidence=mixed
        combined=combined.set_frame_rate(48000).set_channels(2)
        delta=(len(combined)-(end-start))/1000
        audio=audio[:start]+combined+audio[end:]
        left['end']=round(left['start']+left_end/1000,3)
        right['start']=round(left['start']+right_start/1000,3);right['end']=round((start+len(combined))/1000,3)
        mix_id='polish-overlap-'+str(len(events)+1)
        left['overlap_mix']=right['overlap_mix']=mix_id
        for r in rows[i+2:]:r['start']=round(r['start']+delta,3);r['end']=round(r['end']+delta,3)
        events.append(dict(spec,status='mixed',mix=mix_id,**evidence))
    return audio,dict(duration_seconds=len(audio)/1000,rows=rows),events


def polish_measured_pauses(audio,timeline,plan):
    from pydub.silence import detect_silence
    rows=copy.deepcopy(timeline['rows']);events=[]
    for text in plan.get('pause_polish_texts',[]):
        matches=[i for i,r in enumerate(rows) if r.get('kind')=='speech' and r.get('text')==text]
        if len(matches)!=1:raise ValueError('Pause edit must match one exact turn')
        i=matches[0];row=rows[i]
        if row.get('overlap_mix'):raise ValueError('Do not alter overlap timing with a pause edit')
        start,end=round(row['start']*1000),round(row['end']*1000);clip=audio[start:end]
        quiet=[(a,b) for a,b in detect_silence(clip,min_silence_len=450,silence_thresh=-42,seek_step=10) if a>100 and b<len(clip)-100]
        chunks=[];cursor=0;removed=0
        for a,b in quiet:
            chunks.append(clip[cursor:a+125]);cursor=b-125;removed+=b-a-250
        if not removed:continue
        chunks.append(clip[cursor:])
        replacement=clip._spawn(b''.join(x.raw_data for x in chunks))
        audio=audio[:start]+replacement+audio[end:]
        delta=(len(replacement)-len(clip))/1000;row['end']=round(row['end']+delta,3)
        for r in rows[i+1:]:r['start']=round(r['start']+delta,3);r['end']=round(r['end']+delta,3)
        events.append(dict(text=text,removed_seconds=-delta,quiet_intervals_ms=quiet,retained_gap_ms=250,threshold_dbfs=-42))
    return audio,dict(duration_seconds=len(audio)/1000,rows=rows),events


def update_package(plan, rows, duration, audio):
    date=plan['date'];title=plan['title'];sources=plan['sources']
    description=("Alex, Jamie and Rufus examine Amodei's dated safety claims, Meta's service outage, and SK Telecom's South Korean A.ll launch. "
       "Jamie's Try This uses an explicitly hypothetical recording to test transcription errors; no claimed trial result.\n\n"
       + '\n'.join(sources.values()) + '\n\nFollow The AI Edge for weekday AI news and practical analysis. '
       'What changed. Who wins. What you do next.\n\nThis episode is brought to you by TheLEDGR — decision-grade AI signal. https://theledgr.io')
    metadata=json.loads(Path('episode_metadata.json').read_text())
    stories=metadata['stories'][:3]
    stories[0]['facts']=["Amodei discussed limited model interpretability in the CBS interview.","He disputed a ten-percent extinction probability.","His denial about models too dangerous to release was given in Wednesday's interview.","CBS describes the later Model Seven report; interview and report are separate dated evidence."]
    stories[0]['published_at']=stories[0]['published']='2026-12-14T00:00:00Z'
    stories[0]['summary']='CBS interview published Sunday evening; distinguish the Wednesday answers from the subsequently published Model Seven report.'
    stories[0]['data_points']=['Interview Wednesday December 9; publication Sunday December 13','Model Seven report described by CBS as following the interview by 24 hours']
    stories[1]['source_url']=stories[1]['link']=sources['meta']
    stories[1]['facts']=["Reuters reports Meta apps and Muse affected.","Instagram reports were approximately 34000 at 11:45 p.m. Eastern Sunday and above 400 at 2:31 a.m. Monday.","Meta business incidents were marked resolved while Reuters described apps recovering.","The cause remained unconfirmed."]
    stories[1]['data_points']=['34000 reports near 23:45 Eastern Sunday','more than 400 near 02:31 Eastern Monday']
    stories[1]['summary']='Meta services were recovering after an outage; dated crowdsourced reports are not unique affected-user counts.'
    stories[2]['facts']=["SKT announced A.ll for December 15 in South Korea.","Inbound question calls are carrier-neutral without an app.","Non-SKT text users need RCS-capable handsets.","Delegated app actions require approval and user identity checks; outbound agent calls initially serve SKT customers."]
    stories[2]['summary']='Question access and delegated app actions have distinct eligibility and authentication requirements.'
    stories[2]['limitations_or_qualifiers']=['South Korean launch; inbound questions, texts, and delegated app actions have different requirements.','Outbound agent calls initially available to SKT customers.']
    for story in stories:
        story.pop('jamie_transformation_case',None)
        story['editorial_case']={'new_development':story['summary'],'practical_payoff':'Inspect the evidence and access limitations discussed in the repaired transcript.'}
    for index,updates in plan.get('verified_story_overrides',{}).items():stories[int(index)].update(updates)
    metadata['supplemental_verified_sources']=plan.get('supplemental_verified_sources',[])
    metadata.update(title=title,stories=stories,duration_seconds=round(duration),minutes=round(duration/60,2),show_notes=description)
    Path('episode_metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
    Path('producer_desk').mkdir(exist_ok=True)
    Path('producer_desk/'+date+'-verified-repair-sources.json').write_text(json.dumps(dict(date=date,sources=sources,stories=stories,
        basis='Producer source inspection and targeted correction; supersedes conflicting initial generated packets'),indent=2)+'\n')
    audio.with_suffix('.json').write_text(json.dumps(dict(title=title,description=description),indent=2)+'\n')
    body=transcript(rows,title,date);audio.with_suffix('.txt').write_text(body);Path('script_'+date+'.txt').write_text(body)
    feed=ET.parse('feed.xml'); channel=feed.getroot().find('channel')
    matches=[i for i in channel.findall('item') if date in (i.findtext('guid') or '')]
    if len(matches)!=1: raise ValueError('Need one permanent dated GUID')
    item=matches[0];guid=item.findtext('guid')
    for key,value in [('title',title),('description',description),('pubDate',format_datetime(dt.datetime.now(dt.timezone.utc)))]:
        node=item.find(key)
        if node is None: node=ET.SubElement(item,key)
        node.text=value
    item.find('enclosure').set('length',str(audio.stat().st_size))
    for child in item:
        if child.tag.endswith('}duration'): child.text=f'{int(duration)//60}:{int(duration)%60:02d}'
        if child.tag.endswith('}encoded'): child.text=description
    feed.write('feed.xml',encoding='utf-8',xml_declaration=True)
    from rss_metadata import synchronize_summaries
    synchronize_summaries('feed.xml')
    assert item.findtext('guid')==guid
    chapters=[dict(startTime=r['start'],title={1:'Cold open and cast introduction',2:'Amodei: claims and evidence',3:'Meta outage and Rufus global desk',4:'SK Telecom phone agents and Jamie Try This',5:'The Edge: next actions'}[r['segment']]) for r in rows if r['kind']=='segment']
    audio.with_suffix('.chapters.json').write_text(json.dumps(dict(version='1.2.0',chapters=chapters),indent=2)+'\n')
    Path('jamie_transformation_case.json').write_text(json.dumps(dict(feature_mode='hypothetical',tool='Gemini Transcribe 1',source_url=sources['practical'],episode_date=date,result_basis='Proposed test; not performed',listener_action='Test correction, speaker change and deadline against the recording'),indent=2)+'\n')
    for old in Path('episode_audio').glob('clip_'+date+'.*'):
        saved=Path('_preserved_clips');saved.mkdir(exist_ok=True);old.rename(saved/old.name)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',required=True);parser.add_argument('--source',required=True);args=parser.parse_args()
    plan=json.loads(Path(args.plan).read_text());date=plan['date'];source=Path(args.source)
    from production_calendar import assert_production_allowed
    assert_production_allowed(date)
    if date != dt.datetime.now(dt.timezone.utc).date().isoformat(): raise ValueError('Dated same-day repair only')
    original=source/f'podcast_{date}.mp3'
    if digest(original)!=plan['source_sha256']: raise ValueError('Wrong source master')
    timeline=json.loads(original.with_suffix('.timeline.json').read_text());validate_plan(plan,timeline)
    from production_standards import require_script,require_duration
    # Existing audio has measured timing; word-count estimates must not force padding.
    # The assembled and encoded master still must strictly exceed 22 minutes.
    require_script(transcript(preview_rows(plan,timeline),plan['title'],date),date,enforce_word_floor=False)
    cache=Path('_targeted_takes');cache.mkdir(exist_ok=True)
    audio=AudioSegment.from_file(original).set_frame_rate(48000).set_channels(2)
    count=[0]
    def render(turn,previous,reference):
        count[0]+=1;print('Targeted turn',count[0],turn['speaker'],flush=True)
        return render_turn(turn,previous,reference,cache)
    mixed,new_timeline,changes=assemble(audio,timeline,plan,render)
    mixed,new_timeline,overlap_events=apply_additional_overlaps(mixed,new_timeline,plan)
    mixed,new_timeline,pause_events=polish_measured_pauses(mixed,new_timeline,plan)
    require_duration(len(mixed)/1000,date)
    output=Path('episode_audio')/original.name;output.parent.mkdir(exist_ok=True)
    wav=cache/'assembly.wav';mixed.export(wav,format='wav')
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(wav),'-af','loudnorm=I=-16:TP=-1.8:LRA=11','-ar','48000','-ac','2','-b:a','192k',str(output)],check=True)
    duration=len(AudioSegment.from_file(output))/1000
    if abs(duration-new_timeline['duration_seconds'])>0.1: raise ValueError('Unexpected encoding timing change')
    new_timeline['duration_seconds']=duration
    output.with_suffix('.timeline.json').write_text(json.dumps(new_timeline,indent=2)+'\n')
    update_package(plan,new_timeline['rows'],duration,output)
    report=dict(date=date,cycle=plan['cycle'],source_sha256=plan['source_sha256'],audio_sha256=digest(output),
        duration_seconds=duration,additional_overlap_events=overlap_events,pause_polish_events=pause_events,changed_turns=count[0],retained_source='Unchanged intervals copied from the preserved source master; no regeneration',changes=changes,
        actual_listening=False,review_status='pending exact-master review',reasons=plan['reasons'])
    Path('targeted_repair_report.json').write_text(json.dumps(report,indent=2)+'\n')
    from audio_engineering import write_engineering_report
    write_engineering_report(output,Path('audio_engineering_report.json'))
    print(json.dumps(report),flush=True)


if __name__=='__main__': main()
