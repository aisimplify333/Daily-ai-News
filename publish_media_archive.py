"""Publish immutable media assets, then build a small website artifact."""
import hashlib,json,os,re,shutil,subprocess,urllib.request
from pathlib import Path
REPO=os.environ['GITHUB_REPOSITORY'];BASE='https://aisimplify333.github.io/Daily-ai-News'
def gh(*args): return subprocess.check_output(['gh',*args],text=True)
def main():
 from rss_metadata import synchronize_summaries
 synchronize_summaries('feed.xml')
 out=Path('_site');shutil.rmtree(out,ignore_errors=True);out.mkdir();mapping={};releases={}
 # Every publishing/recovery route must retain the dated master's review contract.
 import xml.etree.ElementTree as ET
 from upgrade_acceptance import require_saved_review
 for item in ET.parse('feed.xml').findall('.//item'):
  enclosure=item.find('enclosure')
  if enclosure is None:continue
  rel=enclosure.get('url','').removeprefix(BASE+'/')
  match=re.search(r'podcast_(20\d\d-\d\d-\d\d)\.mp3$',rel)
  if match:require_saved_review(Path(rel),match.group(1))
 files=[p for p in Path('episode_audio').rglob('*') if p.suffix in ('.mp3','.mp4')]
 files += [p for p in Path('episode_art').rglob('*') if p.is_file() and p.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.gif')]
 for p in files:
  digest=hashlib.sha256(p.read_bytes()).hexdigest();name=digest[:16]+'-'+p.name
  match=re.search(r'20\d\d-\d\d',p.name);tag='media-'+(match.group() if match else 'evergreen')
  if tag not in releases:
   try: data=json.loads(gh('release','view',tag,'--repo',REPO,'--json','assets'))
   except subprocess.CalledProcessError:
    gh('release','create',tag,'--repo',REPO,'--target','main','--title',tag,'--notes','Immutable AI Edge media archive.','--latest=false')
    data={'assets':[]}
   releases[tag]={x['name']:x for x in data['assets']}
  existing=releases[tag].get(name)
  if existing and (existing.get('state')!='uploaded' or existing.get('size')!=p.stat().st_size):
   # A superseded run can leave an incomplete upload. The original remains in git.
   gh('release','delete-asset',tag,name,'--repo',REPO,'--yes')
   del releases[tag][name]
  if name not in releases[tag]:
   tmp=Path('_media_upload')/name;tmp.parent.mkdir(exist_ok=True);shutil.copyfile(p,tmp)
   gh('release','upload',tag,str(tmp),'--repo',REPO);tmp.unlink()
   releases[tag][name]={'name':name,'size':p.stat().st_size,'state':'uploaded'}
  url=f'https://github.com/{REPO}/releases/download/{tag}/{name}'
  mapping[p.as_posix()]=url
 # Verify all feed enclosures' migrated objects before any deployment.
 import xml.etree.ElementTree as ET
 for e in ET.parse('feed.xml').findall('.//enclosure'):
  old=e.get('url','');rel=old.removeprefix(BASE+'/')
  if rel in mapping:
   request=urllib.request.Request(mapping[rel],headers={'Range':'bytes=0-1023'})
   with urllib.request.urlopen(request,timeout=60) as response:
    sample=response.read(1024)
    assert sample[:3]==b'ID3' or (sample and sample[0]==255), 'Unplayable migrated enclosure'
 dirs=('episodes','listen','assets','growth')
 for d in dirs:
  if Path(d).exists():shutil.copytree(d,out/d,dirs_exist_ok=True)
 for p in Path('.').iterdir():
  if p.is_file() and (p.suffix in ('.html','.xml','.css','.js','.png','.jpg','.ico') or p.name in ('robots.txt','CNAME','.nojekyll')):shutil.copyfile(p,out/p.name)
 # Retain transcripts and metadata without republishing audio binaries.
 for p in Path('episode_audio').rglob('*'):
  if p.is_file() and p.suffix not in ('.mp3','.mp4','.wav'):
   target=out/p;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
 for p in out.rglob('*'):
  if not p.is_file() or p.suffix not in ('.html','.xml','.json','.js','.txt'):continue
  s=p.read_text()
  # RSS GUIDs are permanent identities, even when they look like media URLs.
  # Protect their exact markup while relocating playable media addresses.
  guids = []
  if p.suffix == '.xml':
   def protect_guid(match):
    guids.append(match.group(0))
    return f'__AI_EDGE_PERMANENT_GUID_{len(guids)-1}__'
   s=re.sub(r'<guid\b[^>]*>.*?</guid>', protect_guid, s, flags=re.DOTALL)
  for old,new in sorted(mapping.items(),key=lambda x:-len(x[0])):
   for prefix in (BASE+'/', '/Daily-ai-News/', '../../','../','./','/',''):
    s=s.replace(prefix+old,new)
  for index,guid in enumerate(guids):
   s=s.replace(f'__AI_EDGE_PERMANENT_GUID_{index}__',guid)
  p.write_text(s)
 source_guids=[(g.text,dict(g.attrib)) for g in ET.parse('feed.xml').findall('.//item/guid')]
 published_guids=[(g.text,dict(g.attrib)) for g in ET.parse(out/'feed.xml').findall('.//item/guid')]
 assert source_guids == published_guids, 'Publication changed permanent episode identities'
 # Browser bookmarks can follow an old media path through Pages' 404 handler.
 # Audio clients use the rewritten RSS enclosure; HTML is not an HTTP redirect.
 redirects={'/Daily-ai-News/'+old:new for old,new in mapping.items()}
 redirect_json=json.dumps(redirects).replace('<', '\\u003c')
 (out/'404.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8">'
  '<meta name="viewport" content="width=device-width, initial-scale=1">'
  '<title>The AI Edge archive</title><main><h1>The AI Edge archive</h1>'
  '<p id="message">This page has moved or is unavailable.</p>'
  '<a id="destination" href="/Daily-ai-News/episodes/">Browse episodes</a></main>'
  '<script>const media='+redirect_json+';let path;try{path=decodeURIComponent(location.pathname)}catch{}'
  'if(media[path]){document.getElementById("message").textContent="Opening the archived media…";'
  'document.getElementById("destination").href=media[path];location.replace(media[path]);}</script></html>')
 size=sum(p.stat().st_size for p in out.rglob('*') if p.is_file());assert size<900_000_000, f'Website exceeds budget: {size}'
 Path('media_migration_report.json').write_text(json.dumps({'media_count':len(mapping),'site_bytes':size,'mapping':mapping,'original_git_media_preserved':True},indent=2))
 print(json.dumps({'media_count':len(mapping),'site_bytes':size}))
if __name__=='__main__': main()
