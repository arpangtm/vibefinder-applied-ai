"""MusicBrainz recordings, exact metadata search and context-derived tag discovery.

Public read requests need no key. Requests are serialized at <=1/second and
cached. MusicBrainz supplies metadata/tags, not playback or measured audio.
"""
import json
import os
import re
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from uuid import UUID
from src.agent import AgentResult
from src.codex_planner import codex_generate
from src.retriever import normalize
from src import catalog_cache, regional

class CatalogUnavailable(RuntimeError):
    pass

_CACHE = {}
_LOCK = threading.Lock()
_REQUEST_LOCK = threading.Lock()
_LAST_REQUEST = 0.0
_UNAVAILABLE_UNTIL = 0.0
_USER_AGENT = os.getenv('MUSICBRAINZ_USER_AGENT', 'VibeFinder/0.4 (local educational music discovery; https://musicbrainz.org/doc/MusicBrainz_API)')


def mb_json(query, limit=40, entity='recording'):
    return mb_request(entity,{'query':query,'limit':min(100,max(1,limit))})


def mb_request(entity,params):
    global _LAST_REQUEST, _UNAVAILABLE_UNTIL
    if entity not in ('recording','artist'):raise ValueError('Invalid MusicBrainz entity.')
    collection='recordings' if entity=='recording' else 'artists'
    key=(entity,tuple(sorted(params.items())))
    with _LOCK:
        cached=_CACHE.get(key)
        if cached and time.monotonic()-cached[0]<1800:return cached[1]
    url='https://musicbrainz.org/ws/2/'+entity+'/?'+urlencode({**params,'fmt':'json'})
    with _REQUEST_LOCK:
        # Single-flight cache check after waiting behind another request.
        with _LOCK:
            cached = _CACHE.get(key)
            if cached and time.monotonic()-cached[0] < 1800:
                return cached[1]
        if time.monotonic()<_UNAVAILABLE_UNTIL:
            raise CatalogUnavailable('MusicBrainz is temporarily unavailable. Retrying live requests after a short cooldown.')
        for attempt in range(2):
            wait = 1.1-(time.monotonic()-_LAST_REQUEST)
            if wait>0:time.sleep(wait)
            _LAST_REQUEST = time.monotonic()
            try:
                request = Request(url,headers={'User-Agent':_USER_AGENT,'Accept':'application/json'})
                with urlopen(request,timeout=15) as response:data=json.load(response)
                if not isinstance(data,dict) or not isinstance(data.get(collection),list):
                    raise CatalogUnavailable('MusicBrainz returned an incomplete response.')
                with _LOCK:
                    if len(_CACHE)>=128:_CACHE.clear()
                    _CACHE[key]=(time.monotonic(),data)
                return data
            except HTTPError as exc:
                if exc.code in (429,503) and attempt==0:
                    try:retry=float(exc.headers.get('Retry-After','2'))
                    except (ValueError,TypeError):retry=2
                    if retry<=5:
                        time.sleep(max(1.1,retry));continue
                if exc.code in (429,503):
                    _UNAVAILABLE_UNTIL=time.monotonic()+60
                    raise CatalogUnavailable('MusicBrainz is busy or rate-limiting requests. Please retry shortly; no substitute catalog was used.') from exc
                raise CatalogUnavailable('MusicBrainz search failed. Please retry shortly.') from exc
            except CatalogUnavailable:raise
            except Exception as exc:
                _UNAVAILABLE_UNTIL=time.monotonic()+60
                raise CatalogUnavailable('Cannot reach MusicBrainz. Please retry shortly.') from exc


def quoted(value):
    # A literal Lucene phrase: user text cannot inject query operators.
    return '"'+value.replace('\\','\\\\').replace('"','\\"')+'"'


def text_query(term, artist=False):
    term=' '.join(term.strip().split())[:300]
    if artist:return 'artist:'+quoted(term)
    if ' by ' in term.lower():
        title,name=re.split(r'\s+by\s+',term,maxsplit=1,flags=re.I)
        return '(recording:'+quoted(title)+' AND artist:'+quoted(name)+')'
    words=term.split()
    clauses=['recording:'+quoted(term)+'^5','artist:'+quoted(term)]
    # Accept title + artist in one search box without assuming all words are a title.
    if 2<=len(words)<=12:
        for index in range(1,len(words)):
            clauses.append('(recording:'+quoted(' '.join(words[:index]))+' AND artist:'+quoted(' '.join(words[index:]))+')')
    return '('+' OR '.join(clauses)+')'


def artwork_candidates(releases):
    """Prefer album art, then a bounded set of edition-specific covers."""
    def preference(release):
        group=release.get('release-group',{})
        return (group.get('primary-type')!='Album',
                'Compilation' in group.get('secondary-types',[]),release.get('date','9999'))
    groups=[];editions=[]
    for release in sorted(releases,key=preference):
        for value,kind,output in ((release.get('release-group',{}).get('id'),'release-group',groups),
                                  (release.get('id'),'release',editions)):
            try:identifier=str(UUID(value))
            except (ValueError,TypeError,AttributeError):continue
            url=f'https://coverartarchive.org/{kind}/{identifier}/front-250'
            if url not in output:output.append(url)
    return groups[:2]+editions[:2]


def recordings(data):
    songs=[]
    for raw in data.get('recordings',[]):
        try:identifier=str(UUID(raw['id']))
        except (KeyError,ValueError,TypeError,AttributeError):continue
        if not isinstance(raw.get('title'),str) or not raw['title'] or raw.get('video') is True:continue
        credits=raw.get('artist-credit',[])
        artist=''.join(c.get('name',c.get('artist',{}).get('name',''))+c.get('joinphrase','') for c in credits if isinstance(c,dict)).strip()
        if not artist:continue
        releases=raw.get('releases',[])
        release=next((r for r in releases if r.get('release-group',{}).get('primary-type')=='Album'),releases[0] if releases else {})
        covers=artwork_candidates(releases)
        tags=[t['name'].lower() for t in raw.get('tags',[]) if isinstance(t,dict) and isinstance(t.get('name'),str)]
        songs.append({'id':identifier,'title':raw['title'],'artist':artist,
            'album':release.get('title',''),'genre':', '.join(tags[:3]) or 'Untagged',
            'tags':tags,'artist_ids':[c.get('artist',{}).get('id') for c in credits if isinstance(c,dict) and c.get('artist',{}).get('id')],'duration_ms':raw.get('length'),'source_url':'https://musicbrainz.org/recording/'+identifier,
            'source':'musicbrainz','artwork_url':covers[0] if covers else None,'artwork_candidates':covers,'preview_url':None,
            'energy':None,'mood':None,'features_measured':False,
            '_search_score':float(raw.get('score',0)), 'disambiguation':raw.get('disambiguation','')})
    return deduplicate(songs)


def deduplicate(songs):
    out=[];seen=set()
    for song in songs:
        key=(normalize(song['title']),normalize(song['artist']))
        if key not in seen:seen.add(key);out.append(song)
    return out


def search_tracks(term, artist=False, limit=35):
    if not isinstance(term,str) or not term.strip():return []
    try:
        songs=recordings(mb_json(text_query(term,artist),limit))
        catalog_cache.remember(songs)
    except CatalogUnavailable:
        songs=catalog_cache.cached_title(term,limit)
        if not songs:raise
    q=normalize(term)
    return sorted(songs,key=lambda s:(0 if q in (normalize(s['title']),normalize(s['artist']),normalize(s['title']+' '+s['artist'])) else 1,-s['_search_score']))


MOODS={'calm':['ambient','classical','chillout'],'chill':['chillout','downtempo','ambient'],
 'relaxed':['chillout','jazz','acoustic'],'happy':['pop','dance-pop','funk'],
 'euphoric':['trance','house','dance'],'intense':['rock','drum and bass','metal'],
 'focused':['ambient','instrumental','minimalism'],'melancholy':['folk','singer-songwriter','slowcore'],
 'romantic':['soul','jazz','r&b'],'confident':['hip hop','funk','soul']}
WEATHER_TAGS={'clear':['pop','funk'],'cloudy':['indie pop','trip hop'],'rain':['downtempo','ambient'],
 'snow':['classical','ambient'],'storm':['post-rock','dark ambient']}
TIME_TAGS={'morning':['soul','acoustic'],'afternoon':['funk','indie pop'],'evening':['jazz','soul'],'night':['ambient','downtempo']}
SEASON_TAGS={'spring':['indie pop','folk'],'summer':['reggae','house'],'autumn':['folk','acoustic'],'winter':['classical','ambient']}
GENRE_TAGS={'edm':'electronic','lofi':'lo-fi','r&b':'rhythm and blues'}


def tag_weights(profile,environment=None):
    env=environment or {};weights={}
    def add(tags,weight):
        for tag in tags:weights[tag]=weights.get(tag,0)+weight
    if profile.get('genre'):add([GENRE_TAGS.get(profile['genre'],profile['genre'])],12)
    add(MOODS.get(profile.get('mood'),[]),8)
    energy=profile.get('energy',.5)
    add(['ambient','downtempo'] if energy<.4 else ['dance','electronic'] if energy>.75 else ['indie pop','soul'],2)
    add(WEATHER_TAGS.get(env.get('weather'),[]),3)
    add(TIME_TAGS.get(env.get('time_of_day'),[]),2)
    add(SEASON_TAGS.get(env.get('season'),[]),1)
    if env.get('temperature_c') is not None:
        add(['ambient','acoustic'] if env['temperature_c']<10 else ['reggae','funk'] if env['temperature_c']>27 else [],1)
    if profile.get('likes_acoustic'):add(['acoustic'],3)
    excluded=set(profile.get('exclude_genres',[]))
    return {tag:weight for tag,weight in weights.items() if not any(g in tag for g in excluded)}


def retrieval_queries(profile,environment=None):
    weights=tag_weights(profile,environment)
    tags=sorted(weights,key=lambda t:(-weights[t],t))
    if not tags:return []
    groups=[tags[:3],tags[3:7]]
    return ['('+' OR '.join('tag:'+quoted(t) for t in group)+')' for group in groups if group]


def discover(profile,environment=None):
    songs=[];failures=[]
    for query in retrieval_queries(profile,environment):
        try:songs.extend(recordings(mb_json(query,40)))
        except CatalogUnavailable as exc:
            failures.append(str(exc))
            if not songs:
                # A simpler query can succeed while a broad index query is busy.
                # Still uses the same provider, global rate limiter and retry policy.
                weights=tag_weights(profile,environment)
                tag=max(weights,key=weights.get) if weights else None
                if tag:
                    try:
                        songs.extend(recordings(mb_json('tag:'+quoted(tag),40)))
                        if songs:failures.append('Broad MusicBrainz search was unavailable; used a narrower '+tag+' tag query.')
                    except CatalogUnavailable:pass
            break
    if not songs and failures:
        songs=catalog_cache.cached_tags(tag_weights(profile,environment))
        if not songs:raise CatalogUnavailable(failures[0])
        failures.append('MusicBrainz is temporarily unavailable. Showing previously verified, locally cached MusicBrainz recordings; metadata may be older.')
    else:
        catalog_cache.remember(songs)
    weights=tag_weights(profile,environment)
    for song in songs:
        song['_tag_score']=sum(weight for tag,weight in weights.items() if tag in song.get('tags',[]))
    return sorted(deduplicate(songs),key=lambda s:(-s['_tag_score'],-s.get('_search_score',0),s['title'])),failures


def library():
    songs,failures=discover({}, {})
    return {'songs':songs,'source':'musicbrainz','catalog_status':'cached' if any(s.get('_catalog_cached') for s in songs) else 'live','warnings':failures}


def rank_schema():
    fields={'id':{'type':'string'},'fit':{'type':'number'},'reason':{'type':'string'}}
    return {'type':'object','properties':{'tracks':{'type':'array','items':{'type':'object',
        'properties':fields,'required':list(fields),'additionalProperties':False}}},'required':['tracks'],'additionalProperties':False}


def rank_with_codex(request,profile,songs,k,environment=None):
    items=[{**{key:song[key] for key in ('id','title','artist','album','genre','tags')},'regional_evidence':song.get('regional_evidence',[]),'audio_features':song.get('audio_features',{}),'feature_source':song.get('feature_source')} for song in songs]
    prompt=('Rank only the supplied real songs for the listener request and preferences. '
        'Use musical knowledge when you recognize a recording; otherwise explain the metadata-based uncertainty. '
        'Do not treat title keyword overlap as the goal. Consider vibe, genre, energy, mood and variety. '
        'For a regional_target, prefer around 60% candidates with matching regional_evidence, with the rest global. Region evidence does not confirm lyrics language. Respect explicit language requests over geography. '
        'Use supplied provider audio_features when present; missing features are unknown. Do not invent measured audio features. Return up to '+str(k)+' distinct ids, ordered best first. '
        'fit is a heuristic 0–1 judgment, not an enjoyment probability. Each reason should explain a musical fit '
        'or explicitly admit uncertainty. Prefer artist diversity. Respect excluded genres.\n'
        +json.dumps({'request':request,'preferences':profile,'environment':environment or {},'candidates':items}))
    data=json.loads(codex_generate(prompt,output_schema=rank_schema()))
    allowed={song['id']:song for song in songs};ranked=[];seen=set()
    for pick in data.get('tracks',[]):
        key=pick.get('id');fit=pick.get('fit');reason=pick.get('reason')
        if key not in allowed or key in seen or isinstance(fit,bool) or not isinstance(fit,(int,float)) or not 0<=fit<=1 or not isinstance(reason,str):continue
        seen.add(key);ranked.append({**allowed[key],'fit':round(fit,3),'reasons':reason[:600]})
        if len(ranked)>=k:break
    if not ranked:raise ValueError('Model returned no valid catalog ids.')
    return ranked


def fallback_rank(songs,k):
    # Retrieval selected artists/styles using the planned profile. No invented
    # per-track energy, tempo, mood or precision scores are assigned here.
    ranked=[];used=set();remaining=list(songs)
    while remaining and len(ranked)<k:
        index=next((i for i,song in enumerate(remaining) if song['artist'] not in used),0)
        song=remaining.pop(index);used.add(song['artist'])
        ranked.append({**song,'reasons':'Matched a context-derived community-tag query. Tags: '+(', '.join(song.get('tags',[])[:5]) or 'none returned')+'. Track-level mood and energy are not measured; use Codex for a semantic ranking.'})
    return ranked


def real_recommend(payload,local_recommend):
    mode=payload.get('search_mode','vibe')
    request=payload.get('request','')
    if not isinstance(request,str):raise ValueError('Request must be text.')
    if mode=='title':
        if not request.strip():raise ValueError('Enter a title or artist.')
        songs=search_tracks(request,limit=35)
        return {**AgentResult(request=request,ok=bool(songs),planner='catalog',
            message='' if songs else 'No matching songs in the MusicBrainz catalog.').to_dict(),
            'recommendations':[{**song,'rank':i,'reasons':'Catalog search match.'} for i,song in enumerate(songs,1)],
            'provider':'catalog','catalog_source':'musicbrainz','catalog_status':'cached' if any(s.get('_catalog_cached') for s in songs) else 'live',
            'warnings':['MusicBrainz is temporarily unavailable. Showing matching, previously verified cached recordings.'] if any(s.get('_catalog_cached') for s in songs) else []}
    # Reuse the existing validated interpretation, but not the simulated picks
    # or their confidence, warnings about catalog size, or synthetic-song trace.
    target=regional.target_region(payload)
    base=local_recommend(payload)
    if not base['ok']:return {**base,'catalog_source':'musicbrainz'}
    profile=base['profile']
    regional_songs,regional_warnings=regional.discover_region(target,profile,mb_json,mb_request,recordings,CatalogUnavailable)
    try:songs,failures=discover(profile,base['environment'])
    except CatalogUnavailable as exc:
        if not regional_songs:raise
        songs=[];failures=[str(exc)]
    songs=deduplicate(regional_songs+songs)
    failures=regional_warnings+failures
    exclude=profile.get('exclude_genres',[])
    aliases={'hip hop':'hip-hop/rap','edm':'dance','r&b':'r&b/soul','folk':'singer/songwriter'}
    songs=[s for s in songs if not any(g in s['genre'].lower() or aliases.get(g,g) in s['genre'].lower() for g in exclude)]
    warnings=list(failures)
    if target:warnings.append('Regional picks use artist-country or community-tag evidence. Lyrics language is not confirmed, and track-level mood may be untagged.')
    provider=base.get('provider','rules');k=profile.get('k',5)
    if provider=='codex' and songs:
        try: ranked=rank_with_codex(request,profile,songs,k,{**base['environment'],'regional_target':target,'regional_blend_target':min(k,__import__('math').ceil(k*.6)) if target else 0})
        except Exception as exc:
            provider='rules';ranked=fallback_rank(songs,k)
            warnings.append('Codex track ranking was unavailable ('+str(exc)+'); showing community-tag retrieval matches without fit scores.')
    else:ranked=fallback_rank(songs,k)
    ranked=regional.blend(ranked,songs,k,target,profile)
    warnings.extend(w for w in base['warnings'] if 'planner failed' in w or 'unavailable' in w)
    if provider!='codex':warnings.append('Offline results use weighted community-tag retrieval, not track-level semantic or audio analysis.')
    result=AgentResult(request=request,ok=bool(ranked),planner='llm' if provider=='codex' else 'rules',
        profile=profile,environment=base['environment'],context_used=base['context_used'],
        message='' if ranked else 'No songs matched your constraints. Try another vibe or allow another genre.',
        warnings=warnings,grounding=base['grounding']).to_dict()
    result.update(recommendations=[{**{key:value for key,value in song.items() if not key.startswith('_')},'rank':i} for i,song in enumerate(ranked,1)],
        provider=provider,catalog_source='musicbrainz',catalog_status=('mixed' if any(s.get('_catalog_cached') for s in songs) and any(not s.get('_catalog_cached') for s in songs) else 'cached' if any(s.get('_catalog_cached') for s in songs) else 'live'),confidence=0.0,
        regional=regional.summary(target,ranked,songs),
        model_status={'requested':payload.get('provider','rules'),'planning':base.get('provider','rules'),'ranking':provider},
        trace=[step for step in base['trace'] if step['step'] in ('check_input','retrieve','plan','environment','validate_profile')])
    result['trace'].append({'step':'live_catalog','detail':{'source':'musicbrainz','queries':retrieval_queries(profile,base['environment']),'tag_weights':tag_weights(profile,base['environment']),'candidates':len(songs),'ranking':provider,'audio_features_available':False}})
    return result
