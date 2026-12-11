"""Owner-authorized targeted Friday repair. Preserve the source master."""
import hashlib,json,subprocess,xml.etree.ElementTree as ET
from pathlib import Path
from pydub import AudioSegment
DATE='2026-12-11'
A=Path('episode_audio'); SOURCE=A/f'podcast_{DATE}.mp3'; DEST=A/'corrected'/SOURCE.name
REPLACE={25:"I'm serious. Which checks does Huang actually describe, and what would establish that they work?",26:"Huang's public prepared statement describes planned physical inspections, GPU identity and location checks, and end-user disclosure and licensing requirements. Those are described safeguards. What we don't yet have here is independent evidence that they will be effective. That distinction matters.",76:"I should separate my view of market discipline from the human consequences. MetroNews reports that hundreds of jobs will be affected by the pause. That does not establish a precise layoff count, but we cannot claim nobody is affected. These are people's livelihoods.",77:"That's the distinction I'd stand behind. Technology demand, project financing and the price investors pay are different questions. And none of those abstractions should erase the people affected by a construction pause."}
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def main():
 if DEST.exists(): raise RuntimeError('Corrected master exists; do not regenerate')
 data=json.loads((A/f'podcast_{DATE}.timeline.json').read_text()); rows=data['rows']
 assert rows[26]['text'].endswith('inspection or disclosure process.')
 assert "Nobody's lost a job" in rows[76]['text']
 assert rows[114]['kind']=='segment' and rows[114]['segment']==5
 assert SOURCE.stat().st_size==24201261
 original=AudioSegment.from_file(SOURCE); original_sha=sha(SOURCE)
 from hybrid_tts_router_v3_1 import route_text_to_file
 cache=Path('_friday_repair_takes');cache.mkdir(exist_ok=True)
 def render(speaker,text):
  key=hashlib.sha256((speaker+'\n'+text).encode()).hexdigest();p=cache/(key+'.mp3')
  if not p.exists(): route_text_to_file(text,speaker,p)
  clip=AudioSegment.from_file(p)
  assert len(clip)>400
  return clip.apply_gain(-19-clip.dBFS).fade_in(6).fade_out(8)+AudioSegment.silent(duration=110)
 output=AudioSegment.empty(); newrows=[]
 def append(piece,row):
  nonlocal output
  row=dict(row);row['start']=len(output)/1000;output+=piece;row['end']=len(output)/1000;newrows.append(row)
 for i,row in enumerate(rows):
  if i==114:
   feature_start=len(output)/1000
   for line in Path('producer_desk/2026-12-11-jamie-restoration.txt').read_text().splitlines():
    if not line.strip():continue
    speaker,text=line.split(': ',1)
    append(render(speaker,text),{'kind':'speech','speaker':speaker,'text':text,'segment':4,'feature':'Jamie Try This'})
   feature_end=len(output)/1000
  start=round(row['start']*1000);stop=round(rows[i+1]['start']*1000) if i+1<len(rows) else len(original)
  piece=render(row['speaker'],REPLACE[i]) if i in REPLACE else original[start:stop]
  revised=dict(row,original_row=i)
  if i in REPLACE:revised['text']=REPLACE[i]
  append(piece,revised)
 assert len(output)>1320000, 'Under 22 minutes: retain takes; do not publish or pad'
 DEST.parent.mkdir(exist_ok=True)
 wav=cache/'assembly.wav';output.export(wav,format='wav')
 subprocess.run(['ffmpeg','-y','-v','error','-i',str(wav),'-af','loudnorm=I=-16:TP=-1.5:LRA=11','-ar','44100','-b:a','192k',str(DEST)],check=True)
 subprocess.run(['ffmpeg','-v','error','-i',str(DEST),'-f','null','-'],check=True)
 duration=len(AudioSegment.from_file(DEST))/1000;assert duration>1320
 DEST.with_suffix('.timeline.json').write_text(json.dumps({'duration_seconds':duration,'rows':newrows},indent=2))
 transcript='\n'.join(f"{r['speaker']}: {r['text']}" if r['kind']=='speech' else f"### SEGMENT {r['segment']}" if r['kind']=='segment' else '' for r in newrows)
 DEST.with_suffix('.txt').write_text(transcript);(A/f'podcast_{DATE}.txt').write_text(transcript)
 tree=ET.parse('feed.xml');item=next(i for i in tree.findall('./channel/item') if DATE in i.find('enclosure').get('url',''))
 item.find('enclosure').set('url','https://aisimplify333.github.io/Daily-ai-News/'+DEST.as_posix());item.find('enclosure').set('length',str(DEST.stat().st_size))
 note="Corrected and expanded Friday edition: spoken inspection/disclosure and employment-impact claims corrected; Jamie's hypothetical draft-checking experiment restored. No hands-on result claimed. Three AI discussions plus the practical feature. Sources: https://punchbowl.news/wp-content/uploads/2026.12.10-Statement-of-Jensen-Huang.pdf ; https://wvmetronews.com/2026/12/09/nscale-temporarily-pausing-construction-at-sprawling-monarch-compute-campus-as-company-seeks-to-finalize-financing-for-data-centers/ ; https://blog.google/products-and-platforms/products/chrome/gemini-chrome-skills-update/"
 for child in list(item):
  tag=child.tag.split('}')[-1]
  if tag in ('description','summary'):child.text=note
  if tag=='duration':child.text=str(round(duration))
  if tag=='chapters':item.remove(child)
 tree.write('feed.xml',encoding='utf-8',xml_declaration=True)
 meta=json.loads((A/f'podcast_{DATE}.json').read_text());meta['description']=note;(A/f'podcast_{DATE}.json').write_text(json.dumps(meta,indent=2))
 from episode_pages import build
 build()
 assert sha(SOURCE)==original_sha
 Path('producer_desk/2026-12-11-audio-repair-result.json').write_text(json.dumps({'duration_seconds':duration,'feature_seconds':feature_end-feature_start,'original_sha256':original_sha,'corrected_sha256':sha(DEST),'full_decode_pass':True,'listened':False},indent=2))
if __name__=='__main__':main()
