"""Prepared demo data only: no HTTP clients, subprocesses, or model calls."""
from datetime import datetime,timezone
from functools import lru_cache
import json
from pathlib import Path
from zoneinfo import ZoneInfo
from src.environment import season_for,time_for

DATA=Path(__file__).resolve().parent.parent/'assets'/'demo'

@lru_cache(maxsize=1)
def bootstrap():
    return {'catalog':json.loads((DATA/'catalog.json').read_text()),'locations':json.loads((DATA/'locations.json').read_text()),
        'languages':{'ne':'Nepali','hi':'Hindi','ja':'Japanese','pt':'Portuguese','de':'German','en':'English','zxx':'Instrumental'},
        'mode':'instant_demo','external_requests':0}


def resolve(payload,now=None):
    if not isinstance(payload,dict):raise ValueError('Expected an object.')
    value=payload.get('location_id') or payload.get('location') or 'kathmandu'
    if not isinstance(value,str):raise ValueError('Choose a prepared demo location.')
    key=value.strip().casefold()
    locations=bootstrap()['locations']
    match=next((p for p in locations if key in (p['id'].casefold(),p['name'].casefold(),p['name'].split(',')[0].casefold(),p['name'].split(',')[-1].strip().casefold(),p['country_code'].casefold())),None)
    if not match:raise ValueError('Prepared demo locations: Kathmandu, Mumbai, Tokyo, Rio de Janeiro, Berlin. Open live mode for other locations.')
    local=(now or datetime.now(timezone.utc)).astimezone(ZoneInfo(match['timezone']))
    snapshot=match['snapshot']
    return {'location_id':match['id'],'location':match['name'],'region':{'country_code':match['country_code'],'source':'Prepared demo location'},
        'timezone':match['timezone'],'local_time':local.isoformat(timespec='seconds'),'languages':match['languages'],
        'context':{'weather':snapshot['weather'],'temperature_c':snapshot['temperature_c'],'time_of_day':time_for(local.hour),'season':season_for(local.month,match['southern'])},
        'source':'Prepared Open-Meteo snapshot','weather_live':False,'observed_at':snapshot['observed_at'],'captured_at':snapshot['captured_at'],
        'mode':'instant_demo','external_requests':0}


def recommend(payload,now=None):
    """JSON counterpart of the browser's local scoring engine."""
    import re,math,time,unicodedata
    started=time.perf_counter();data=bootstrap();environment=resolve(payload,now)
    request=payload.get('request','')
    if not isinstance(request,str) or len(request)>500:raise ValueError('Request must be text of at most 500 characters.')
    mode=payload.get('search_mode','vibe')
    if mode not in ('vibe','title'):raise ValueError('Invalid search mode.')
    language=payload.get('language','auto')
    if language not in ('auto','any',*data['languages']):raise ValueError('Unknown language preference.')
    def tokens(value):
        value=''.join(c for c in unicodedata.normalize('NFKD',str(value).lower()) if not unicodedata.combining(c))
        return re.findall(r'[^\W_]+(?:-[^\W_]+)*',value,flags=re.U)
    words=tokens(request);wordset=set(words);negated=set()
    for i,word in enumerate(words):
        if word in ('no','without','exclude','excluding','avoid'):negated.update(words[i+1:i+4])
    lex=json.loads((DATA/'lexicon.json').read_text())
    hits={key:any(w in wordset and w not in negated for w in terms) for key,terms in lex.items()}
    ctx=environment['context']
    energy=({'clear':.65,'cloudy':.45,'rain':.35,'snow':.3,'storm':.35}[ctx['weather']]+{'morning':.55,'afternoon':.65,'evening':.45,'night':.25}[ctx['time_of_day']]+{'spring':.6,'summer':.7,'autumn':.45,'winter':.35}[ctx['season']])/3
    valence=.65 if ctx['weather']=='clear' else .45;acoustic=.65 if ctx['weather'] in ('rain','cloudy') else .45
    if hits['calm']:energy=.25
    if hits['focus']:energy=.3
    if hits['energy']:energy=.85
    if hits['happy']:valence=.85
    if hits['sad']:valence=.2
    if hits['romance']:energy=.35;valence=.55;acoustic=.65
    if hits['acoustic']:acoustic=.85
    genres=['pop','rock','metal','jazz','folk','classical','electronic','hip-hop','rap','soul','r&b','country','lofi']
    requested=[g for g in genres if g in wordset and g not in negated];excluded=[g for g in genres if g in negated]
    count=re.search(r'\b(?:top|give me)\s+(\d{1,2})\b',request,re.I);k=max(1,min(20,int(count[1]))) if count else 5
    tags=set(w for key,terms in lex.items() if hits[key] for w in terms)
    profile={'energy':energy,'valence':valence,'acousticness':acoustic,'focus':hits['focus'],'requested_genres':requested,'excluded_genres':excluded,'tags':sorted(tags),'k':k,'method':'local text + audio features'}
    target=environment['languages'] if language=='auto' else [] if language=='any' else [language]
    songs=data['catalog']['songs'];warnings=[]
    if mode=='title':
        split=re.split(r'\s+by\s+',request,maxsplit=1,flags=re.I);wanted=tokens(split[0]);artist=tokens(split[1]) if len(split)>1 else []
        if not wanted:raise ValueError('Enter a title or artist.')
        ranked=[{**s,'reasons':'Local catalog title/artist match.'} for s in songs if all(t in tokens(s['title'] if artist else s['title']+' '+s['artist']) for t in wanted) and (not artist or (' '+' '.join(artist)+' ') in (' '+' '.join(tokens(s['artist']))+' '))]
    else:
        if request.strip() and request.strip()!='music for right now' and not any(hits.values()) and not requested:warnings.append('This local demo understands common moods, activities and genres. Try calm, energetic, acoustic, study or happy.')
        def score(s):
            features=s.get('audio_features',{});distances=[(abs(features[key]-profile[key]),weight) for key,weight in [('energy',3),('valence',1.5),('acousticness',1)] if isinstance(features.get(key),(int,float))]
            feature=1-sum(d*w for d,w in distances)/sum(w for d,w in distances) if distances else .35
            stags=set(tokens(' '.join(s.get('demo_tags',[]))))
            overlap=len(tags&stags)/max(len(tags),1);genre=.1 if any(g in stags for g in requested) else 0
            instrumental=features.get('instrumentalness',0)*.05 if hits['focus'] else 0
            return max(0,min(1,.88*feature+.12*overlap+genre+instrumental))
        pool=sorted(({**s,'_score':score(s)} for s in songs if not any(g in s.get('demo_tags',[]) for g in excluded)),key=lambda s:(-s['_score'],s['id']))
        used=set();used_artists=set()
        def take(items,n):
            chosen=[];remaining=[s for s in items if s['id'] not in used]
            while len(chosen)<n and remaining:
                artists=used_artists
                i=next((i for i,s in enumerate(remaining) if s.get('primary_artist',s['artist']) not in artists),0)
                s=remaining.pop(i);chosen.append(s);used.add(s['id']);used_artists.add(s.get('primary_artist',s['artist']))
            return chosen
        local=[s for s in pool if s.get('language') in target]
        if language not in ('auto','any'):ranked=take(local,k)
        elif target:
            ranked=take(local,math.ceil(k*.6));ranked+=take([s for s in pool if s.get('language') not in target],k-len(ranked));ranked+=take(pool,k-len(ranked))
        else:ranked=take(pool,k)
        ranked=[{**s,'fit':round(s['_score'],2),'reasons':f"Local audio-feature match. Target energy {round(energy*100)}%. {data['languages'].get(s.get('language'),'Language unclassified')}; language labels are prepared estimates. Weather is a labeled snapshot; time and season are calculated now."} for s in ranked]
        if target and not local:warnings.append('No catalog tracks match this language and the current exclusions.')
    return {'ok':bool(ranked),'request':request,'planner':'catalog' if mode=='title' else 'local_features','provider':'local','catalog_source':'prepared_reccobeats','catalog_status':'local','mode':'instant_demo','profile':profile,
        'environment':ctx,'surroundings':environment,'recommendations':[{**{key:value for key,value in s.items() if not key.startswith('_')},'rank':i} for i,s in enumerate(ranked,1)],'warnings':warnings,
        'grounding':['Ranked now using prepared real recordings and available ReccoBeats audio features.','Language and genre labels are prepared estimates; lyrics are not independently verified.'],
        'regional':{'country_code':environment['region']['country_code'],'regional_tracks':sum(s.get('language') in target for s in ranked),'language_targets':target},
        'elapsed_ms':round((time.perf_counter()-started)*1000,2),'external_requests':0,'message':'' if ranked else 'No matching songs in the prepared demo catalog.'}
