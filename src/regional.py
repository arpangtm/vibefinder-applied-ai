"""Regional discovery from catalog evidence, not inferred nationality/language.

Artist country and community tags provide a discovery boost. They never prove
lyrics language. Unknown countries and explicit global requests get no boost.
"""
import math
import re
from uuid import UUID
from src import catalog_cache

REGIONAL_TAGS={'NP':['nepali music','nepali folk','nepali pop','nepali']}


def country_code(value):
    return value.upper() if isinstance(value,str) and re.fullmatch(r'[A-Za-z]{2}',value) else None


def target_region(payload):
    mode=payload.get('regional_mode','auto')
    if mode not in ('auto','global','nepali'):raise ValueError('Unknown regional mode.')
    request=payload.get('request','').casefold()
    # Explicit requests beat inferred surroundings. A language request disables
    # automatic geographic quotas; it does not certify the catalog's language.
    language_regions={'nepali':'NP','nepalese':'NP','hindi':'IN','tamil':'IN','telugu':'IN','punjabi':'IN','bengali':'BD',
        'japanese':'JP','korean':'KR','french':'FR','german':'DE','portuguese':'PT','brazilian':'BR','thai':'TH',
        'indonesian':'ID','turkish':'TR','italian':'IT','spanish':'ES','mexican':'MX','nigerian':'NG'}
    for language,country in language_regions.items():
        if re.search(r'\b'+language+r'\b',request):
            if re.search(r'\b(?:no|without|exclude)\s+'+language+r'\b',request):return None
            # A matching local country remains preferred in shared languages.
            local=(payload.get('region') or {}).get('country_code') if isinstance(payload.get('region') or {},dict) else None
            if language=='portuguese' and local=='BR':return 'BR'
            if language=='spanish' and local in ('MX','AR','CO','CL','PE','ES'):return local
            return country
    if re.search(r'\benglish\b',request):return None
    if mode=='global':return None
    if mode=='nepali':return 'NP'
    region=payload.get('region') or {}
    if not isinstance(region,dict):raise ValueError('Region must be an object.')
    return country_code(region.get('country_code'))


def matches(song,country):
    return any(e.get('country_code')==country for e in song.get('regional_evidence',[]) if isinstance(e,dict))


def compatible(song,profile):
    genre=profile.get('genre')
    if not genre:return True
    aliases={'edm':['electronic','dance','edm'],'lofi':['lo-fi','lofi'],'r&b':['r&b','rhythm and blues','soul']}
    terms=aliases.get(genre,[genre])
    # Artist tags are a weak discovery hint, not measured track-level features.
    searchable=' '.join([song.get('genre',''),*song.get('tags',[]),*song.get('regional_artist_tags',[])]).casefold()
    return any(term.casefold() in searchable for term in terms)


def cached_region(country):
    return [{**s,'_catalog_cached':True,'_search_score':0} for s in catalog_cache.read_index().values() if matches(s,country)]


def discover_region(country,profile,search,browse,parse,error_type):
    if not country:return [],[]
    warnings=[];songs=[]
    def quote(value):return '"'+value.replace('"','\\"')+'"'
    tags=REGIONAL_TAGS.get(country,[])
    query='country:'+country+(' OR '+' OR '.join('tag:'+quote(t) for t in tags) if tags else '')
    try:
        artists=search('('+query+')',25,entity='artist').get('artists',[])
        def relevance(a):
            names={t.get('name','').casefold() for t in a.get('tags',[])}
            return (sum(t in names for t in tags)*10 + (4 if profile.get('genre') in names else 0),float(a.get('score',0)))
        artists=sorted(artists,key=relevance,reverse=True)
        for artist in artists[:3]:
            try:
                identifier=str(UUID(artist.get('id')))
            except (ValueError,TypeError,AttributeError):continue
            names=[t.get('name','') for t in artist.get('tags',[]) if isinstance(t.get('name'),str)]
            direct=artist.get('country')==country
            if not direct and not any(t.casefold() in tags for t in names):continue
            try:
                data=browse('recording',{'artist':identifier,'limit':35,'inc':'artist-credits'})
                for song in parse(data):
                    # Browse may include collaborations: verify this artist is credited.
                    if identifier not in song.get('artist_ids',[]):continue
                    evidence={'country_code':country,'basis':'artist-country' if direct else 'artist-regional-tag',
                        'artist_id':identifier,'artist':artist.get('name',''),'source_url':'https://musicbrainz.org/artist/'+identifier}
                    song['regional_evidence']=[evidence];song['regional_artist_tags']=names
                    songs.append(song)
            except error_type as exc:
                warnings.append(str(exc));break
    except error_type as exc:warnings.append(str(exc))
    if songs:catalog_cache.remember(songs)
    ids={s['id'] for s in songs}
    songs.extend(s for s in cached_region(country) if s['id'] not in ids)
    songs=[s for s in songs if compatible(s,profile)]
    if not songs:warnings.append('Regional discovery for '+country+' found no available recordings matching your constraints. Showing global matches; no regional songs were invented.')
    elif any(s.get('_catalog_cached') for s in songs):warnings.append('Regional discovery includes previously fetched MusicBrainz metadata from the local cache.')
    return songs,warnings


def blend(ranked,candidates,k,country,profile):
    if not country:return ranked
    eligible=[s for s in candidates if matches(s,country) and compatible(s,profile)]
    if not eligible:return ranked
    quota=min(len(eligible),math.ceil(k*.6))
    selected=[s for s in ranked if matches(s,country)][:quota]
    selected_ids={s['id'] for s in selected}
    remaining=[s for s in eligible if s['id'] not in selected_ids]
    while remaining and len(selected)<quota:
        used={s['artist'] for s in selected}
        index=next((i for i,s in enumerate(remaining) if s['artist'] not in used),0)
        song=remaining.pop(index)
        selected.append({**song,'reasons':('Regional discovery boost: Codex suggested this song for '+country+'; ReccoBeats confirmed the title and credited artist. Country association and lyrics language remain unverified.' if song.get('source')=='reccobeats' else 'Regional discovery boost: MusicBrainz links this artist to '+country+'. This is regional catalog evidence; lyrics language and track-level vibe are unverified.')})
        selected_ids.add(song['id'])
    # Preserve model order among selected picks; fill remaining global slots.
    pool=[s for s in ranked if s['id'] not in selected_ids and not matches(s,country)]
    pool.extend(s for s in candidates if s['id'] not in selected_ids and s['id'] not in {x['id'] for x in pool} and not matches(s,country))
    selected.extend({**s,'reasons':s.get('reasons','Global community-tag discovery match.')} for s in pool[:max(0,k-len(selected))])
    # Small regional-only pools can still fill a useful mix.
    for s in ranked:
        if len(selected)>=k:break
        if s['id'] not in {x['id'] for x in selected}:selected.append(s)
    return selected[:k]


def summary(country,ranked,candidates):
    return {'mode':'regional_blend' if country else 'global','country_code':country,
        'regional_candidates':sum(matches(s,country) for s in candidates) if country else 0,
        'regional_tracks':sum(matches(s,country) for s in ranked) if country else 0,
        'language_verified':False,'basis':'Artist country or regional community tags; not confirmed lyrics language.'}
