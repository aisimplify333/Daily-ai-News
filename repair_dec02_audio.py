"""One bounded correction of the December 2 master; never regenerate the episode."""
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from pydub import AudioSegment

DATE = '2026-12-02'
BASE = 'https://aisimplify333.github.io/Daily-ai-News'
AUDIO = Path('episode_audio')
SOURCE = AUDIO / f'podcast_{DATE}.mp3'
DEST = AUDIO / 'corrected' / f'podcast_{DATE}.mp3'
# Exact timeline indices are checked against the pinned original timeline hash.
REPLACE = {
 1: "Parents are asking a federal court to remove Gemini from Google's education products. The lawsuit was filed December first. What changes for schools before a court has ruled?",
 5: "Welcome to The AI Edge. I'm Alex, with Jamie and Rufus. December second, twenty-twenty-six. This is our corrected edition: two news discussions, an editorial correction, and Jamie's practical experiment. Let's get into it.",
 10: "According to the Associated Press, parents filed Tuesday in Marshall, Texas, seeking removal of Gemini from Google's education products. These are allegations, not findings by a court.",
 19: "Google did respond. It told AP its tools support learning and give educators control, and said it would review the claims.",
 38: "Watch for the court's actual orders. We should not assume an injunction or compulsory disclosure follows automatically from a filing.",
 58: "Back to the deployment offer. Buyers should ask when engineers would actually be available, and what work the contract covers.",
 68: "An editorial correction before Jamie's feature. We have withdrawn our third story about a new Claude Frontier Academy launch. Our cited source did not establish the launch date, funding, training target or named participants. We should not have presented those claims as verified news. The original recording also included an unsourced hospital example; that has been removed. Here is Jamie's clearly hypothetical museum experiment.",
 104: "This is a hypothetical museum application of image-understanding AI, not a deployed system or a tested result. OpenAI's GPT-4o announcement describes image input and conversation. That establishes a capability, not the accuracy or safety of this proposed museum guide.",
 106: "For this proposed workflow, a visitor takes a picture and asks the model for a description, then asks a follow-up. A museum would need to supply verified information about the artwork. Recognizing shapes in an image is different from knowing who painted it or what it means.",
 120: "Museum staff would have to verify the information and test the descriptions with the people using them. A model can invent visual details. A collection database does not guarantee that every answer is correct. This proposed guide would need to admit uncertainty, and visitors would need a way to ask a person.",
 154: "School administrators now have another legal dispute to consider. Whether it changes a particular school's plans is something to ask that school, not assume.",
 156: "The outcome remains open. Google has responded, the parents have made allegations, and the court's decisions are still what matter.",
}
DELETE = set(range(11,19)) | set(range(20,27)) | {28,31,33,34,57,59,60,62} | set(range(69,89)) | set(range(98,104)) | set(range(107,119)) | set(range(121,126)) | set(range(127,138)) | set(range(141,146)) | set(range(157,190))
# Source-backed planning record; no invented results or third-story substitute.
SOURCES = ['https://apnews.com/article/a3b8f1b853c318cfc2d34a5c29cb77ae',
           'https://openai.com/index/hello-gpt-4o/']


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    plan = json.loads(Path('producer_desk/2026-12-02-audio-repair-plan.json').read_text())
    timeline_path = AUDIO / f'podcast_{DATE}.timeline.json'
    assert sha(timeline_path) == plan['timeline_sha256'], 'Timeline changed: do not apply stale cuts'
    assert SOURCE.stat().st_size == 44534061, 'Unexpected original master'
    assert not DEST.exists(), 'Correction already exists; no repeated TTS'
    original_sha = sha(SOURCE)
    original = AudioSegment.from_file(SOURCE)
    data = json.loads(timeline_path.read_text())
    rows = data['rows']
    assert len(rows) > 192 and rows[161]['text'].startswith('Right, Jamie has been')
    assert rows[62]['text'].startswith('A short sponsor break')
    assert rows[46]['speaker'] == 'RUFUS' and rows[46]['text'].startswith('Right. Imagine')
    from hybrid_tts_router_v3_1 import route_text_to_file
    takes = Path('_dec02_repair_takes'); takes.mkdir(exist_ok=True)
    replacements = {}
    for index, text in REPLACE.items():
        take = takes / f'{index}.mp3'
        route_text_to_file(text, rows[index]['speaker'], take)
        clip = AudioSegment.from_file(take)
        assert len(clip) > 500
        old = original[round(rows[index]['start']*1000):round(rows[index]['end']*1000)]
        clip = clip.apply_gain(old.dBFS - clip.dBFS)
        replacements[index] = clip.fade_in(8).fade_out(12) + AudioSegment.silent(duration=150)
    manifest = json.loads(Path('specialty_audio/library/manifest.json').read_text())
    entry = next(x for x in manifest['sounds'] if x['name'] == 'conference_v2')
    ambience = Path('specialty_audio/library') / entry['file']
    assert entry['enabled_in_daily'] and entry['listening_review'] == 'approved'
    assert sha(ambience) == entry['sha256']
    bed = AudioSegment.from_file(ambience)
    output = AudioSegment.empty(); newrows=[]; retained=[]
    for i,row in enumerate(rows):
        if i in DELETE:
            continue
        start = round(row['start']*1000)
        stop = round(rows[i+1]['start']*1000) if i+1 < len(rows) else len(original)
        assert stop >= start
        piece = replacements.get(i, original[start:stop])
        if i == 46:
            # Approved empty-foyer room tone kept quietly beneath the imagined scene.
            bg = (bed * (len(piece)//len(bed)+1))[:len(piece)]
            bg = bg.apply_gain(-42-bg.dBFS).fade_in(450).fade_out(500)
            piece = piece.overlay(bg)
        # Short fades only at edited joins, never overlap or delete speech.
        if i-1 in DELETE or i in replacements:
            piece = piece.fade_in(min(8,len(piece))) if len(piece) else piece
        if i+1 in DELETE:
            piece = piece.fade_out(min(8,len(piece))) if len(piece) else piece
        current = dict(row); current['start'] = len(output)/1000
        current['end'] = (len(output)+len(piece))/1000
        if i in REPLACE: current['text'] = REPLACE[i]
        current['original_row'] = i
        newrows.append(current); output += piece
        if i not in replacements: retained.append(i)
    DEST.parent.mkdir(parents=True,exist_ok=True)
    temp = DEST.with_suffix('.wav'); output.export(temp,format='wav')
    subprocess.run(['ffmpeg','-y','-v','error','-i',str(temp),'-af','loudnorm=I=-16:TP=-1.5:LRA=11','-ar','44100','-codec:a','libmp3lame','-b:a','192k',str(DEST)],check=True)
    temp.unlink()
    subprocess.run(['ffmpeg','-v','error','-i',str(DEST),'-f','null','-'],check=True)
    duration = len(AudioSegment.from_file(DEST))/1000
    assert 600 < duration < data['duration_seconds']
    # Keep original MP3 and timeline byte-identical; corrected assets have a new URL.
    corrected_timeline = {'version':1,'method':'original-assembly-row-edits','duration_seconds':duration,'rows':newrows}
    DEST.with_suffix('.timeline.json').write_text(json.dumps(corrected_timeline,indent=2)+'\n')
    transcript = '\n'.join((f"### SEGMENT {r['segment']}" if r['kind']=='segment' else f"{r['speaker']}: {r['text']}" if r['kind']=='speech' else '') for r in newrows)
    DEST.with_suffix('.txt').write_text(transcript+'\n')
    # Public transcript URL already advertised in RSS: update to the actual corrected speech.
    (AUDIO/f'podcast_{DATE}.txt').write_text(transcript+'\n')
    tree=ET.parse('feed.xml'); items=tree.findall('./channel/item')
    item=next(x for x in items if x.find('enclosure') is not None and x.find('enclosure').get('url','').endswith(f'podcast_{DATE}.mp3'))
    guid=item.findtext('guid'); enclosure=item.find('enclosure')
    enclosure.set('url',f'{BASE}/{DEST.as_posix()}'); enclosure.set('length',str(DEST.stat().st_size))
    note = ('Corrected audio edition, December 2: lawsuit date and Google response corrected; '
            'unsupported academy story explicitly withdrawn; unsourced hospital example and duplicate sponsor question removed; '
            'Jamie museum experiment tightened and clearly hypothetical. Original paid master retained. '
            'Two verified news discussions and an editorial correction replace the original three-story claim. '
            'Sponsor: The Ledger — https://theledgr.io. Sources: '+ ' '.join(SOURCES) +
            ' OpenAI/AWS: https://openai.com/index/openai-aws-reinvent-2026/')
    for child in list(item):
        tag=child.tag.split('}')[-1]
        if tag in ('description','summary'): child.text=note
        if tag=='duration': child.text=str(round(duration))
        if tag=='chapters': item.remove(child) # stale original timing is unsafe
    assert item.findtext('guid')==guid
    tree.write('feed.xml',encoding='utf-8',xml_declaration=True)
    meta=json.loads((AUDIO/f'podcast_{DATE}.json').read_text());meta['description']=note
    (AUDIO/f'podcast_{DATE}.json').write_text(json.dumps(meta,indent=2)+'\n')
    from episode_pages import build
    build()
    assert sha(SOURCE)==original_sha
    feature_start=next(r['start'] for r in newrows if r.get('original_row')==89)
    feature_end=next(r['end'] for r in newrows if r.get('original_row')==149)
    report={'original_sha256':original_sha,'corrected_sha256':sha(DEST),'duration_seconds':duration,
            'jamie_seconds':feature_end-feature_start,'replacement_turns':len(REPLACE),
            'deleted_original_rows':sorted(DELETE),'retained_original_rows':retained,
            'original_master_preserved':True,'guid_preserved':True,'full_decode_pass':True,
            'actual_listening':False,'ambience':'approved conference_v2, -42 dBFS under imagined scene',
            'dynamic_music_ducking_verified':False,'marketing_clip':'old clip withdrawn; do not promote',
            'spotify_corrected_audio_verified':False}
    Path('producer_desk/2026-12-02-audio-repair-result.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))

if __name__=='__main__': main()
