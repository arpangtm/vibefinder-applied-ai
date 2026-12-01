"""Local index of genuine MusicBrainz metadata, never model-invented tracks.

Only public recording metadata is persisted. No requests, prompts, locations,
fit scores or credentials are stored. Outage results are explicitly labeled.
"""
import json
from pathlib import Path
import re
import threading
import unicodedata
from uuid import UUID

ROOT=Path(__file__).resolve().parent.parent
CACHE_PATH=ROOT/'.cache'/'musicbrainz-recordings.json'
SEED_FILES=list((ROOT/'assets').glob('musicbrainz*evidence.json'))
_LOCK=threading.RLock()
_FIELDS=('id','title','artist','album','genre','tags','duration_ms','source_url','source',
         'artist_ids','regional_evidence','regional_artist_tags','artwork_url','artwork_candidates','preview_url','energy','mood','features_measured','disambiguation')


def clean(song):
    if not isinstance(song,dict) or song.get('source')!='musicbrainz':return None
    try:identifier=str(UUID(song.get('id')))
    except (ValueError,TypeError,AttributeError):return None
    if not isinstance(song.get('title'),str) or not isinstance(song.get('artist'),str):return None
    if not song['title'].strip() or not song['artist'].strip():return None
    result={key:song.get(key) for key in _FIELDS}
    result.update(id=identifier,source='musicbrainz',source_url='https://musicbrainz.org/recording/'+identifier,
        energy=None,mood=None,features_measured=False,preview_url=None)
    result['tags']=[tag for tag in (song.get('tags') or []) if isinstance(tag,str)]
    result['artist_ids']=[value for value in (song.get('artist_ids') or []) if isinstance(value,str)]
    result['regional_artist_tags']=[value for value in (song.get('regional_artist_tags') or []) if isinstance(value,str)]
    result['regional_evidence']=[{k:e[k] for k in ('country_code','basis','artist_id','artist','source_url') if k in e}
        for e in (song.get('regional_evidence') or []) if isinstance(e,dict) and e.get('basis') in ('artist-country','artist-regional-tag')
        and isinstance(e.get('country_code'),str) and re.fullmatch('[A-Z]{2}',e['country_code'])]
    return result


def walk(value):
    if isinstance(value,dict):
        song=clean(value)
        if song:yield song
        else:
            for child in value.values():yield from walk(child)
    elif isinstance(value,list):
        for child in value:yield from walk(child)


def read_index():
    songs={}
    # Earlier saved execution evidence contains actual API recordings, not a
    # curated artist pool. Ignore all synthetic and non-MusicBrainz records.
    for path in [*SEED_FILES,CACHE_PATH]:
        try:
            for song in walk(json.loads(path.read_text())):songs[song['id']]=song
        except (OSError,ValueError,TypeError):continue
    return songs


def remember(items):
    valid=[song for item in items if (song:=clean(item))]
    if not valid:return
    with _LOCK:
        songs=read_index()
        for song in valid:
            prior=songs.get(song['id'],{})
            if not song['regional_evidence']:
                song['regional_evidence']=prior.get('regional_evidence',[])
                song['regional_artist_tags']=prior.get('regional_artist_tags',[])
            songs[song['id']]=song
        try:
            CACHE_PATH.parent.mkdir(parents=True,exist_ok=True)
            temporary=CACHE_PATH.with_suffix('.tmp')
            temporary.write_text(json.dumps(list(songs.values())[-5000:],ensure_ascii=False))
            temporary.replace(CACHE_PATH)
        except OSError:pass  # Cache write failure must not break live search.


def tokens(value):
    text=''.join(c for c in unicodedata.normalize('NFKD',value.casefold()) if not unicodedata.combining(c))
    return re.findall(r'\w+',text)


def cached_title(term,limit=35):
    parts=re.split(r'\s+by\s+',term,maxsplit=1,flags=re.I)
    wanted=tokens(parts[0]);artist=tokens(parts[1]) if len(parts)>1 else []
    if not wanted:return []
    matches=[]
    with _LOCK:items=list(read_index().values())
    for song in items:
        title=tokens(song['title']);credited=tokens(song['artist'])
        pool=title+credited if not artist else title
        if all(word in pool for word in wanted) and all(word in credited for word in artist):
            priority=0 if wanted==title else 1 if wanted==credited else 2
            matches.append((priority,song))
    matches.sort(key=lambda pair:(pair[0],pair[1]['title']))
    return [{**song,'_catalog_cached':True,'_search_score':0} for _,song in matches[:limit]]


def cached_tags(weights,limit=80):
    ranked=[]
    with _LOCK:items=list(read_index().values())
    for song in items:
        tags={tag.casefold() for tag in song['tags']}
        score=sum(weight for tag,weight in weights.items() if tag.casefold() in tags)
        if score>0:ranked.append((score,song))
    ranked.sort(key=lambda pair:(-pair[0],pair[1]['title']))
    return [{**song,'_catalog_cached':True,'_tag_score':score,'_search_score':0} for score,song in ranked[:limit]]
