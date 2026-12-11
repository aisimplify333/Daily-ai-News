"""Publish preserved completed Friday audio, without any TTS dependency."""
import json, hashlib, subprocess, xml.etree.ElementTree as ET
from pathlib import Path
DATE='2026-12-11'
A=Path('episode_audio'); DEST=A/'corrected'/f'podcast_{DATE}.mp3'
def main():
 report=json.loads(Path('producer_desk/2026-12-11-audio-repair-result.json').read_text())
 assert hashlib.sha256(DEST.read_bytes()).hexdigest()==report['corrected_sha256']
 assert report['full_decode_pass'] is True and report['duration_seconds']>1320
 duration=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(DEST)],text=True))
 assert duration>1320 and abs(duration-report['duration_seconds'])<1
 subprocess.run(['ffmpeg','-v','error','-i',str(DEST),'-f','null','-'],check=True)
 (A/f'podcast_{DATE}.txt').write_text(DEST.with_suffix('.txt').read_text())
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

 print(json.dumps(report),flush=True)
if __name__=='__main__':main()
