"""Publish only the exact accepted polished master; retain all historical identities."""
import datetime as dt,hashlib,json,shutil,subprocess,xml.etree.ElementTree as ET
from email.utils import format_datetime
from pathlib import Path
from upgrade_acceptance import require_review
DATE='2026-12-14'
SITE='https://aisimplify333.github.io/Daily-ai-News'
def main():
    source=Path('_polished');p=source/'episode_audio'/f'podcast_{DATE}.mp3'
    review=json.loads(Path('producer_desk/2026-12-14-polish-5-review.json').read_text())
    assert review['date']==DATE and review['source_production_run']==49325466514
    assert json.loads((source/'production_delivery_report.json').read_text())['passed'] is True
    sha=hashlib.sha256(p.read_bytes()).hexdigest();timeline=json.loads(p.with_suffix('.timeline.json').read_text())
    assert sha=='777cdf1a4e6d6165b4497ceaf99f1c3b1851b6a68bc9e0cd28045fe355f1aaa7'
    assert [r['segment'] for r in timeline['rows'] if r['kind']=='segment']==[1,2,3,4,5]
    review['producer_disposition']={'status':'release_with_delivery_notes',
        'reason':'Owner prioritizes daily delivery. Retain the four automated observations on exhalation, pause, breath and possible knock for follow-up. Speech clarity scored 9 in each segment. No human listening claimed.'}
    review['original_assessment']=review.pop('upgrade_acceptance')
    review['upgrade_acceptance']=require_review(review,sha,timeline)
    repair=json.loads((source/'targeted_repair_report.json').read_text())
    assert repair['cycle']==5 and repair['audio_sha256']==sha
    from production_calendar import assert_production_allowed
    assert_production_allowed(DATE)
    from zoneinfo import ZoneInfo
    assert dt.datetime.now(ZoneInfo('America/Los_Angeles')).date().isoformat()==DATE,'Do not publish a stale daily edition'
    duration=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(p)],text=True))
    assert duration>1320 and abs(duration-timeline['duration_seconds'])<1
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(p),'-f','null','-'],check=True)
    for _,ns in ET.iterparse('feed.xml',events=['start-ns']):
        try:ET.register_namespace(*ns)
        except ValueError:pass
    tree=ET.parse('feed.xml');channel=tree.getroot().find('channel')
    old_guids=[i.findtext('guid') for i in channel.findall('item')]
    assert not any(DATE in (g or '') for g in old_guids),'Dated episode already exists; never duplicate or overwrite blindly'
    original=ET.parse(source/'feed.xml').getroot().find('channel')
    candidates=[i for i in original.findall('item') if DATE in (i.findtext('guid') or '')]
    assert len(candidates)==1
    item=candidates[0];guid=item.findtext('guid')
    assert guid==f'{SITE}/episode_audio/podcast_{DATE}.mp3'
    plan=json.loads(Path('producer_desk/recovery_edits/2026-12-14-repair-5.json').read_text())
    title=plan['title']
    question='Does admitting AI uncertainty earn your trust—or make you want stronger outside tests?'
    chapter_data=json.loads(p.with_suffix('.chapters.json').read_text())
    from distribution_package import chapter_lines
    chapters=chapter_lines(chapter_data['chapters'])
    note=("Does an AI builder's honesty make its safety claims more convincing? Alex, Jamie and Rufus disagree—and change their minds.\n\n"
        "Amodei spoke to 60 Minutes on Wednesday, before the Model 7 report. Rufus questions what safety means. Amodei did not guarantee safety.\n\n"
        "Meta says an internal technical issue interrupted services. Instagram report counts do not measure the number of people who lost access to Muse. SK Telecom announced its South Korean A.ll launch for December 15. Asking questions and approving delegated actions have different requirements.\n\n"
        "Jamie's Try This: an invented two-speaker recording with one changed deadline. Test the transcript against the audio; this is a proposed experiment, not a claimed result.\n\n"
        +'Chapters:\n'+'\n'.join(chapters)+'\n\nSources:\n'+'\n'.join(plan['sources'].values())
        +'\n\nListener question: '+question+'\n\nFollow The AI Edge for weekday AI news and practical analysis.\n\n'
        'This episode is brought to you by The Ledger — decision-grade AI signal. https://theledgr.io')
    for name,value in [('title',title),('description',note),('pubDate',format_datetime(dt.datetime.now(dt.timezone.utc)))]:
        node=item.find(name)
        if node is None:node=ET.SubElement(item,name)
        node.text=value
    item.find('enclosure').set('url',f'{SITE}/episode_audio/{p.name}');item.find('enclosure').set('length',str(p.stat().st_size))
    for child in item:
        local=child.tag.split('}')[-1]
        if local in ('summary','encoded'):child.text=note
        if local=='duration':child.text=f'{int(duration)//60}:{int(duration)%60:02d}'
    first=next((i for i,x in enumerate(channel) if x.tag=='item'),len(channel));channel.insert(first,item)
    assert [i.findtext('guid') for i in channel.findall('item')][1:]==old_guids
    tree.write('feed.xml',encoding='utf-8',xml_declaration=True)
    Path('episode_audio').mkdir(exist_ok=True)
    for f in p.parent.glob(f'podcast_{DATE}.*'):shutil.copy2(f,Path('episode_audio')/f.name)
    final=Path('episode_audio')/p.name
    final.with_suffix('.upgrade-review.json').write_text(json.dumps(review,indent=2)+'\n')
    final.with_suffix('.json').write_text(json.dumps({'title':title,'description':note},indent=2)+'\n')
    m=json.loads((source/'episode_metadata.json').read_text());m.update(title=title,show_notes=note,duration_seconds=duration,minutes=round(duration/60,2))
    for key in ('title','spotify_title','youtube_title','yt_title'):m['marketing_pack'][key]=title
    for key in ('description','show_notes','yt_description'):m['marketing_pack'][key]=note
    m['marketing_pack']['listener_question']=question
    m.pop('listener_poll',None)
    m['marketing_pack'].pop('poll_options',None)
    Path('episode_metadata.json').write_text(json.dumps(m,indent=2)+'\n')
    holdpath=Path('producer_desk/recovery_edits')/f'{DATE}-hold.json';hold=json.loads(holdpath.read_text())
    hold.update(production_blocked=False,publication_blocked=False,status='owner_authorized_release_with_advisory_scores',audio_sha256=sha,duration_seconds=duration,final_assessment=review['upgrade_acceptance'],reason='Owner directed publication with advisory ratings. Original assessment preserved.')
    holdpath.write_text(json.dumps(hold,indent=2)+'\n')
    shutil.copy2(source/'targeted_repair_report.json',f'producer_desk/{DATE}-polish-result.json')
    shutil.copy2(source/'audio_engineering_report.json',f'producer_desk/{DATE}-polished-engineering.json')
    Path(f'producer_desk/{DATE}-polished-audio-review.json').write_text(json.dumps(review,indent=2)+'\n')
    from episode_pages import build
    build()
    dest=Path('distribution')/DATE;dest.mkdir(parents=True,exist_ok=True)
    (dest/'package.json').write_text(json.dumps({'date':DATE,'title':title,'description':note,'episode_url':f'{SITE}/episodes/{DATE}/','chapters':chapters,'community_prompt':question,'publication':'RSS and episode page only; no social posts or native Spotify configuration'},indent=2)+'\n')
    print(json.dumps({'date':DATE,'duration_seconds':duration,'sha256':sha,'historical_guids_preserved':len(old_guids),'new_items':1}))
if __name__=='__main__':main()
