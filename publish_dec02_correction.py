"""Publish the already rendered correction. No TTS imports or calls."""
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
DATE='2026-12-02'
BASE='https://aisimplify333.github.io/Daily-ai-News'
AUDIO=Path('episode_audio')
DEST=AUDIO/'corrected'/f'podcast_{DATE}.mp3'
SOURCES=['https://apnews.com/article/a3b8f1b853c318cfc2d34a5c29cb77ae','https://openai.com/index/hello-gpt-4o/']
report=json.loads(Path('producer_desk/2026-12-02-audio-repair-result.json').read_text())
assert hashlib.sha256(DEST.read_bytes()).hexdigest()==report['corrected_sha256']
assert report['corrected_sha256']=='56c505e5486296012583ee9016155ff8112f01346a0042bcbd09374bba9ea657'
duration=report['duration_seconds']
transcript=DEST.with_suffix('.txt').read_text().rstrip()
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
