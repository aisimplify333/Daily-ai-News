"""Check model anchors against measured speech; never manufacture an audio score."""
import re

def words(value):
    value=str(value).lower().replace('’',"'")
    value=re.sub(r"(?<=\w)'(?=\w)",'',value)
    value=re.sub(r'\b60\b','sixty',value)
    value=re.sub(r'\b1\b','one',value)
    return re.findall(r'[a-z0-9]+',value)

def validate_timeline_evidence(clip,timeline):
    start,end=clip['start_seconds'],clip['end_seconds']
    rows=[r for r in timeline['rows'] if r.get('kind')=='speech' and r['end']>=start and r['start']<=end]
    ordinary=set('the a an and or is are was were to of in on for with this that it i you we he she they my your its as at from but not'.split())
    for category,rating in clip['upgrade_ratings'].items():
        if rating is None:continue
        speaker={'jamie_range':'JAMIE','rufus_range':'RUFUS'}.get(category)
        for evidence in rating['evidence']:
            anchor=words(evidence['spoken_anchor']);needle=' '.join(anchor)
            if not (set(anchor)-ordinary)&set(words(evidence['audible_observation'])):
                raise ValueError(category+': observation must identify a word in its spoken anchor, not generic praise')
            absolute=start+evidence['seconds'];matched=False
            for i,row in enumerate(rows):
                if speaker and row['speaker']!=speaker:continue
                candidates=rows[i:i+3]
                if speaker:
                    candidates=[]
                    for candidate in rows[i:i+3]:
                        if candidate['speaker'] != speaker:break
                        candidates.append(candidate)
                text=' '.join(words(' '.join(r['text'] for r in candidates)))
                if needle in text and row['start']-8<=absolute<=candidates[-1]['end']+8:
                    matched=True;break
            if not matched:
                raise ValueError(category+': spoken anchor/timestamp does not match the measured speaker timeline')
    return clip
