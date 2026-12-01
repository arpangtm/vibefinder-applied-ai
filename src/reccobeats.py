"""ReccoBeats catalog + feature-based discovery with catalog-checked AI seeds.

ReccoBeats availability countries are market availability, never artist origin.
Country associations proposed by Codex are explicitly labeled as AI suggestions.
"""
from concurrent.futures import ThreadPoolExecutor
import copy
import json
import math
from pathlib import Path
import re
import threading
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from uuid import UUID
from src import music_catalog as legacy,regional
from src.codex_planner import codex_generate

CatalogUnavailable=legacy.CatalogUnavailable
ROOT=Path(__file__).resolve().parent.parent
CACHE_PATH=ROOT/'.cache'/'reccobeats-recordings.json'
SEED_FILES=list((ROOT/'assets').glob('reccobeats*evidence.json'))
_LOCK=threading.RLock()
_RATE=threading.Lock()
_SLOTS=threading.BoundedSemaphore(3)
_RESPONSES={}
_LAST=0.0
_COOLDOWN=0.0
_FEATURE_FIELDS=('energy','valence','acousticness','danceability','tempo','instrumentalness')
_FIELDS=('id','title','artist','artists','artist_ids','album','genre','tags','duration_ms','source','source_url','artwork_url','artwork_candidates','audio_features','feature_source','regional_evidence','popularity','isrc')


def api(path,params=None):
    """Bounded public requests, paced across threads; do not forward secrets."""
    global _LAST,_COOLDOWN
    if not re.fullmatch(r'(track|artist)(/[A-Za-z0-9-]+){0,2}',path):raise ValueError('Invalid catalog path.')
    key=(path,tuple(sorted((params or {}).items())))
    with _LOCK:
        cached=_RESPONSES.get(key)
        if cached and time.monotonic()-cached[0]<1800:return copy.deepcopy(cached[1])
        if time.monotonic()<_COOLDOWN:raise CatalogUnavailable('ReccoBeats is temporarily unavailable; retry shortly.')
    with _SLOTS:
        with _RATE:
            delay=.35-(time.monotonic()-_LAST)
            if delay>0:time.sleep(delay)
            _LAST=time.monotonic()
        url='https://api.reccobeats.com/v1/'+path+('?' +urlencode(params) if params else '')
        try:
            req=Request(url,headers={'User-Agent':'VibeFinder/0.5 (educational music discovery)','Accept':'application/json'})
            with urlopen(req,timeout=12) as response:data=json.load(response)
            if not isinstance(data,dict):raise CatalogUnavailable('ReccoBeats returned an invalid response.')
        except HTTPError as exc:
            if exc.code==404:return {'content':[]}
            if exc.code in (429,503):
                with _LOCK:_COOLDOWN=time.monotonic()+30
            raise CatalogUnavailable(f'ReccoBeats returned HTTP {exc.code}. Please retry shortly.') from exc
        except (OSError,ValueError) as exc:raise CatalogUnavailable('Cannot reach ReccoBeats. Please retry shortly.') from exc
    with _LOCK:
        if len(_RESPONSES)>512:_RESPONSES.clear()
        _RESPONSES[key]=(time.monotonic(),data)
    return copy.deepcopy(data)


def items(data):
    value=data.get('content',[])
    return value if isinstance(value,list) else []


def spotify_url(value,kind='track'):
    return value if isinstance(value,str) and re.fullmatch(r'https://open\.spotify\.com/'+kind+r'/[A-Za-z0-9]{22}',value) else None


def normalize(raw):
    try:identifier=str(UUID(raw.get('id')))
    except (AttributeError,TypeError,ValueError):return None
    title=raw.get('trackTitle');artists=raw.get('artists') or []
    names=[a['name'] for a in artists if isinstance(a,dict) and isinstance(a.get('name'),str) and a['name'].strip()]
    if not isinstance(title,str) or not title.strip() or not names:return None
    return {'id':identifier,'title':title,'artist':', '.join(names),'artists':names,
        'artist_ids':[a.get('id') for a in artists if isinstance(a,dict)],'album':'','genre':'Unclassified','tags':[],
        'duration_ms':raw.get('durationMs'),'source':'reccobeats','source_url':spotify_url(raw.get('href')),
        'artwork_url':'/api/artwork/'+identifier,'artwork_candidates':[],
        'audio_features':{},'feature_source':None,'energy':None,'mood':None,'features_measured':False,
        'preview_url':None,'regional_evidence':[],'popularity':raw.get('popularity',0),'isrc':raw.get('isrc')}


def parse(data):return [song for raw in items(data) if isinstance(raw,dict) and (song:=normalize(raw))]


def read_cache():
    found={}
    for path in [*SEED_FILES,CACHE_PATH]:
        try:data=json.loads(path.read_text())
        except (OSError,ValueError):continue
        rows=data if isinstance(data,list) else data.get('songs',[]) if isinstance(data,dict) else []
        if not isinstance(rows,list):continue
        for s in rows:
            if not isinstance(s,dict) or s.get('source')!='reccobeats':continue
            try:UUID(s['id'])
            except (ValueError,TypeError,KeyError):continue
            if not isinstance(s.get('title'),str) or not isinstance(s.get('artist'),str):continue
            clean={k:s[k] for k in _FIELDS if k in s}
            clean.setdefault('audio_features',{});clean.setdefault('regional_evidence',[])
            clean.setdefault('artwork_candidates',[]);clean.setdefault('tags',[]);clean.setdefault('genre','Unclassified');clean.setdefault('album','')
            clean['artwork_url']='/api/artwork/'+s['id']
            clean['source_url']=spotify_url(s.get('source_url'))
            clean['_catalog_cached']=True
            found[s['id']]=clean
    return found


def remember(songs):
    with _LOCK:
        existing=read_cache()
        for song in songs:
            if song.get('source')!='reccobeats':continue
            prior=existing.get(song['id'],{})
            clean={k:song[k] for k in _FIELDS if k in song}
            evidence=list(prior.get('regional_evidence',[]))
            for entry in clean.get('regional_evidence',[]):
                if entry not in evidence:evidence.append(entry)
            clean['regional_evidence']=evidence
            if not clean.get('audio_features'):clean['audio_features']=prior.get('audio_features',{})
            existing[song['id']]=clean
        try:
            CACHE_PATH.parent.mkdir(parents=True,exist_ok=True)
            temporary=CACHE_PATH.with_suffix('.tmp');temporary.write_text(json.dumps(list(existing.values())[-5000:],ensure_ascii=False));temporary.replace(CACHE_PATH)
        except OSError:pass


def words(value):
    from src.catalog_cache import tokens
    return tokens(value)


def title_matches(song,title):
    wanted=words(title);actual=words(song['title'])
    return bool(wanted) and all(w in actual for w in wanted)


def artist_matches(song,artist):
    wanted=words(artist)
    return bool(wanted) and any(words(name)==wanted for name in song.get('artists',[song['artist']]))


def search_title(term):
    if not isinstance(term,str) or not term.strip():raise ValueError('Enter a song title or artist.')
    parts=re.split(r'\s+by\s+',term.strip(),maxsplit=1,flags=re.I)
    title=parts[0];artist=parts[1] if len(parts)>1 else None
    if len(title)<3:raise ValueError('Enter at least three characters for ReccoBeats search.')
    try:
        songs=parse(api('track/search',{'searchText':title[:300],'size':35}))
        if artist:songs=[s for s in songs if title_matches(s,title) and artist_matches(s,artist)]
        # Artist search is separate: title search alone does not find discography.
        if not artist and not any(words(s['title'])==words(title) for s in songs):
            artists=[a for a in items(api('artist/search',{'searchText':title[:300],'size':5})) if words(a.get('name',''))==words(title)]
            for a in artists[:3]:
                tracks=parse(api('artist/'+str(UUID(a['id']))+'/track',{'size':25}))
                songs.extend(s for s in tracks if artist_matches(s,title))
                if tracks:break
        songs=dedup(songs);remember(songs)
        return songs,[]
    except CatalogUnavailable as exc:
        cached=[s for s in read_cache().values() if (title_matches(s,title) and (not artist or artist_matches(s,artist))) or (not artist and artist_matches(s,title))]
        if not cached:raise
        return cached,[str(exc)+' Showing matching cached ReccoBeats tracks.']


def dedup(songs):
    found={}
    for song in songs:
        key=(tuple(words(song['title'])),tuple(words(song['artist'])))
        if key not in found:found[key]=song
    return list(found.values())


def proposal_schema():
    track={'type':'object','properties':{'title':{'type':'string'},'artist':{'type':'string'},'regional':{'type':'boolean'},'title_aliases':{'type':'array','items':{'type':'string'}},'artist_aliases':{'type':'array','items':{'type':'string'}}},'required':['title','artist','regional','title_aliases','artist_aliases'],'additionalProperties':False}
    return {'type':'object','properties':{'tracks':{'type':'array','items':track}},'required':['tracks'],'additionalProperties':False}


def propose(request,profile,context,country):
    prompt=('Suggest seed songs for a music recommender. Return 5 songs associated with the target country and 2 global songs when a country is supplied; otherwise return 5 diverse global songs. '
        'Use different artists, real recognizable original titles and exact credited artist names. Include title_aliases and artist_aliases with native-script and Romanized spellings for non-Latin catalogs; use [] when no aliases are known. Match the listening request, genre exclusions, vibe and environmental context. '
        'For multilingual countries include appropriate regional diversity; location is a discovery preference, not a claim about the listener nationality. '
        'regional=true means a suggested musical association with the target country, never merely available for sale there. Use false for global picks. '
        'These are unverified suggestions; a separate catalog will check every title and artist. If no credible regional association is known return no regional songs. '
        'Respect explicit requested languages over location. For Japanese/Korean and other scripts prefer original catalog spelling to translated titles. Never invent a track.\n'+json.dumps({'request':request,'preferences':profile,'environment':context,'target_country':country}))
    data=json.loads(codex_generate(prompt,output_schema=proposal_schema()))
    seeds=[]
    for row in data.get('tracks',[])[:7]:
        if isinstance(row,dict) and isinstance(row.get('title'),str) and isinstance(row.get('artist'),str) and isinstance(row.get('regional'),bool) and 0<len(row['title'].strip())<=300 and 0<len(row['artist'].strip())<=200:
            for key in ('title_aliases','artist_aliases'):
                row[key]=[v for v in row.get(key,[]) if isinstance(v,str)] if isinstance(row.get(key,[]),list) else []
            seeds.append(row)
    return seeds


def resolve_seed(seed,country):
    titles=list(dict.fromkeys([seed['title'],*[v for v in seed.get('title_aliases',[]) if isinstance(v,str) and len(v)<=300]]))[:3]
    names=list(dict.fromkeys([seed['artist'],*[v for v in seed.get('artist_aliases',[]) if isinstance(v,str) and len(v)<=200]]))[:3]
    matches=[]
    for title in titles:
        if len(title.strip())<3:continue
        songs=parse(api('track/search',{'searchText':title,'size':35}))
        matches.extend(s for s in songs if any(title_matches(s,t) for t in titles) and any(artist_matches(s,n) for n in names))
        if matches:break
    if matches:
        song=max(matches,key=lambda s:s.get('popularity') or 0)
    else:
        # Native titles and transliterations differ. A separate artist lookup
        # retrieves real discography tracks, never a fabricated translated title.
        tracks=[]
        for name in names:
            if len(name.strip())<3:continue
            artists=[a for a in items(api('artist/search',{'searchText':name,'size':5})) if any(words(a.get('name',''))==words(n) for n in names)]
            for artist in artists[:3]:
                try:identifier=str(UUID(artist.get('id')))
                except (ValueError,TypeError,AttributeError):continue
                discography=[s for s in parse(api('artist/'+identifier+'/track',{'size':25})) if any(artist_matches(s,n) for n in names)]
                exact=[s for s in discography if any(title_matches(s,t) for t in titles)]
                # An ambiguous name alone cannot establish artist identity.
                tracks.extend(exact if len(artists)>1 else discography)
            if tracks:break
        if not tracks:return None
        song=max(tracks,key=lambda s:s.get('popularity') or 0)
    if seed['regional'] and country:
        song['regional_evidence']=[{'country_code':country,'basis':'ai-regional-suggestion','artist':seed['artist'],
            'source':'Codex suggestion; title and artist checked against ReccoBeats','country_verified':False}]
    return song


def recommendations(seeds,profile,size=25):
    if not seeds:return []
    params={'seeds':','.join(s['id'] for s in seeds[:5]),'size':size}
    for preference,parameter in (('energy','energy'),('valence','valence'),('tempo_bpm','tempo')):
        if isinstance(profile.get(preference),(int,float)):params[parameter]=profile[preference]
    if profile.get('likes_acoustic'):params['acousticness']=.75
    return parse(api('track/recommendation',params))


def catalog_state(songs):
    cached=sum(bool(s.get('_catalog_cached')) for s in songs)
    return 'cached' if cached==len(songs) and songs else 'mixed' if cached else 'live'


def feature_score(song,profile):
    features=song.get('audio_features',{});distances=[]
    for pref,field in (('energy','energy'),('valence','valence'),('tempo_bpm','tempo')):
        if isinstance(profile.get(pref),(int,float)) and isinstance(features.get(field),(int,float)):
            distances.append(abs(profile[pref]-features[field])/(200 if field=='tempo' else 1))
    if profile.get('likes_acoustic') and isinstance(features.get('acousticness'),(int,float)):distances.append(1-features['acousticness'])
    return 1-sum(distances)/len(distances) if distances else 0


def enrich(song):
    song=dict(song);features=dict(song.get('audio_features') or read_cache().get(song['id'],{}).get('audio_features') or {})
    if not features:
        try:
            data=api('track/'+song['id']+'/audio-features')
            features={field:data[field] for field in _FEATURE_FIELDS if isinstance(data.get(field),(int,float)) and not isinstance(data[field],bool) and math.isfinite(data[field]) and (0<=data[field]<=1 if field!='tempo' else 0<=data[field]<=400)}
        except CatalogUnavailable:pass
    song['audio_features']=features;song['feature_source']='reccobeats' if features else None
    return song


def library():
    songs=list(read_cache().values())
    if not songs:
        songs=parse(api('track/search',{'searchText':'love','size':25}));remember(songs)
    return {'songs':songs[:100],'source':'reccobeats','catalog_status':catalog_state(songs),'warnings':[]}


def real_recommend(payload,local_recommend):
    mode=payload.get('search_mode','vibe')
    if mode not in ('vibe','title'):raise ValueError('Invalid search mode.')
    request=payload.get('request','')
    if not isinstance(request,str):raise ValueError('Request must be text.')
    if mode=='title':
        songs,warnings=search_title(request)
        result={'request':request,'ok':bool(songs),'planner':'catalog','provider':'catalog','catalog_source':'reccobeats',
            'message':'' if songs else 'No matching tracks in ReccoBeats. Try a title by artist or an artist name.',
            'warnings':warnings,'grounding':[],'recommendations':[{**s,'rank':i,'reasons':'ReccoBeats catalog match.'} for i,s in enumerate(songs,1)],'catalog_status':catalog_state(songs)}
        return result
    country=regional.target_region(payload)
    base=local_recommend(payload)
    if not base['ok']:return {**base,'catalog_source':'reccobeats'}
    profile=base['profile'];warnings=[];songs=[]
    cached=list(read_cache().values())
    regional_cache=[s for s in cached if country and regional.matches(s,country)]
    fitting=[s for s in regional_cache if s.get('audio_features') and feature_score(s,profile)>=.65]
    reuse_region=not profile.get('genre') and len(fitting)>=3 and len({s['artist'] for s in fitting})>=2
    discovery='cached_catalog' if reuse_region else 'unavailable'
    if reuse_region:songs=sorted(regional_cache,key=lambda s:-feature_score(s,profile))[:15]
    if base.get('provider')=='codex' and not reuse_region:
        try:
            proposals=propose(request,profile,base['environment'],country)
            discovery='codex'
            def resolve(seed):
                try:return resolve_seed(seed,country)
                except CatalogUnavailable as exc:return str(exc)
            with ThreadPoolExecutor(max_workers=3) as pool:
                for value in pool.map(resolve,proposals):
                    if isinstance(value,dict):songs.append(value)
                    elif value:warnings.append(value)
            missing=len(proposals)-len(songs)
            if missing:warnings.append(f'{missing} AI seed suggestions had no verified title/artist match and were omitted.')
        except (RuntimeError,ValueError) as exc:warnings.append('AI seed discovery unavailable: '+str(exc))
    global_cache=[s for s in cached if not country or not s.get('regional_evidence')]
    songs=dedup(songs+regional_cache[:20])
    seeds=songs or global_cache[:5]
    try:songs=dedup(songs+recommendations(seeds,profile))
    except CatalogUnavailable as exc:warnings.append(str(exc))
    if not songs:songs=global_cache
    if not songs:raise CatalogUnavailable('ReccoBeats returned no catalog-verified tracks. Try a title search to seed the catalog, or retry Codex discovery.')
    remember(songs)
    # Exclusions use available catalog tags. Untagged tracks remain uncertain;
    # Codex also receives the exclusions and must respect known musical styles.
    excluded=profile.get('exclude_genres',[])
    songs=[s for s in songs if not any(g.casefold() in ' '.join([s.get('genre',''),*s.get('tags',[])]).casefold() for g in excluded)]
    # Audio features help compare energy and acousticness across regional and global candidates.
    with ThreadPoolExecutor(max_workers=3) as pool:enriched=list(pool.map(enrich,songs[:12]))
    songs=enriched+songs[12:]
    remember(enriched)
    k=profile.get('k',5);provider=base.get('provider','rules')
    if provider=='codex' and songs:
        try:ranked=legacy.rank_with_codex(request,profile,songs,k,{**base['environment'],'regional_target':country})
        except Exception as exc:provider='rules';ranked=legacy.fallback_rank(songs,k);warnings.append('Codex ranking unavailable: '+str(exc))
    else:ranked=legacy.fallback_rank(sorted(songs,key=lambda s:-feature_score(s,profile)),k)
    ranked=regional.blend(ranked,songs,k,country,{})
    with ThreadPoolExecutor(max_workers=3) as pool:ranked=list(pool.map(enrich,ranked))
    remember(ranked)
    if country:
        if not any(regional.matches(s,country) for s in ranked):warnings.append('No catalog-matched regional candidates were available for '+country+'. Showing global tracks; no country matches were invented.')
        warnings.append('Regional association is suggested by Codex; ReccoBeats verifies track titles and credited artists, not artist origin or lyrics language. Availability in a country is never used as origin evidence.')
    if provider=='rules':warnings.append('Rules ranking uses available catalog/audio metadata. Enable Codex for fresh regional seed discovery when this country has no saved candidates.')
    warnings.extend(w for w in base.get('warnings',[]) if 'failed' in w or 'unavailable' in w)
    return {**base,'ok':bool(ranked),'provider':provider,'planner':'llm' if provider=='codex' else 'rules','catalog_source':'reccobeats',
        'catalog_status':catalog_state(songs),'confidence':0.0,'warnings':list(dict.fromkeys(warnings)),
        'recommendations':[{**{key:value for key,value in s.items() if not key.startswith('_')},'rank':i} for i,s in enumerate(ranked,1)],
        'regional':{**regional.summary(country,ranked,songs),'country_verified':False,'basis':'AI regional seed suggestions, with titles and artists verified against ReccoBeats.'},
        'trace':[step for step in base.get('trace',[]) if step['step'] in ('check_input','retrieve','plan','environment','validate_profile')]+[{'step':'catalog','detail':{'source':'reccobeats','candidates':len(songs),'regional_target':country,'tracks_with_audio_features':sum(bool(s.get('audio_features')) for s in songs)}}],
        'model_status':{'requested':payload.get('provider','rules'),'planning':base.get('provider'),'ranking':provider,'seed_discovery':discovery}}


_ART={}
def artwork(identifier):
    try:identifier=str(UUID(identifier))
    except (ValueError,TypeError):return None
    with _LOCK:
        if identifier in _ART:return _ART[identifier]
    song=read_cache().get(identifier);url=song.get('source_url') if song else None
    if not spotify_url(url):return None
    try:
        req=Request('https://open.spotify.com/oembed?'+urlencode({'url':url}),headers={'User-Agent':'VibeFinder/0.5'})
        with urlopen(req,timeout=8) as response:data=json.load(response)
        thumbnail=data.get('thumbnail_url')
        if not isinstance(thumbnail,str) or not re.fullmatch(r'https://(?:[A-Za-z0-9-]+\.)*(?:scdn\.co|spotifycdn\.com)/[^\s]+',thumbnail):thumbnail=None
    except (OSError,ValueError):thumbnail=None
    with _LOCK:_ART[identifier]=thumbnail
    return thumbnail
