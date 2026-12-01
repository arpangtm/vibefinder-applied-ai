"""Regional behavior with synthetic isolated metadata; no live service required."""
from datetime import datetime,timezone
import json
import pytest
from src import regional as r,music_catalog as m,catalog_cache as cache,weather,web

ARTIST='835d905a-bdf4-4923-aa85-03eb15c70b43'
def song(n,regional=False,genre='pop'):
    item={'id':f'00000000-0000-4000-8000-{n:012d}','source':'musicbrainz','title':f'Track {n}',
          'artist':f'Artist {n}','artist_ids':[ARTIST],'genre':genre,'tags':[genre],'album':'Album'}
    if regional:item['regional_evidence']=[{'country_code':'NP','basis':'artist-country','artist_id':ARTIST}]
    return item

def test_city_retains_country_without_another_lookup():
    calls=[]
    def fetch(url):
        calls.append(url)
        if 'geocoding' in url:return {'results':[{'name':'Kathmandu','country_code':'NP','latitude':27.72,'longitude':85.32}]}
        return {'current':{'weather_code':0,'temperature_2m':15,'time':'2026-11-30T21:00'},'timezone':'Asia/Kathmandu','utc_offset_seconds':20700}
    result=weather.location_context({'location':'Kathmandu, NP'},fetch=fetch)
    assert result['region']['country_code']=='NP' and len(calls)==2
    assert 'latitude' not in json.dumps(result) and 'longitude' not in json.dumps(result)

def test_coordinates_resolve_country_and_cache_it():
    calls=[]
    def fetch(url):calls.append(url);return {'address':{'country_code':'np','country':'Nepal'}}
    assert weather.country_for_coordinates(27.72,85.32,fetch)=='NP'
    assert weather.country_for_coordinates(27.72,85.32,fetch)=='NP'
    assert len(calls)==1 and 'zoom=3' in calls[0]

def test_unknown_country_stays_unknown():
    assert weather.country_for_coordinates(0,0,lambda url:{}) is None
    assert r.target_region({'request':'calm music','region':{}}) is None
    assert r.target_region({'request':'calm music','region':{'country_code':'NP'}})=='NP'
    assert r.target_region({'request':'English pop','region':{'country_code':'NP'}}) is None
    assert r.target_region({'request':'no Nepali music','region':{'country_code':'NP'}}) is None
    assert r.target_region({'request':'Nepali music','region':{'country_code':'US'}})=='NP'
    assert r.target_region({'request':'calm music','regional_mode':'global','region':{'country_code':'NP'}}) is None
    with pytest.raises(ValueError):r.target_region({'regional_mode':'bad'})

def test_live_regional_metadata_verified_and_persisted():
    seen=[]
    def search(query,limit,entity):
        assert entity=='artist' and 'country:NP' in query
        return {'artists':[{'id':ARTIST,'name':'Test Artist','country':'NP','tags':[{'name':'pop'}]}]}
    def browse(entity,params):
        seen.append(params)
        return {'recordings':[{'id':song(1)['id'],'title':'Track 1','artist-credit':[{'artist':{'id':ARTIST,'name':'Test Artist'}}]}]}
    songs,warnings=r.discover_region('NP',{},search,browse,m.recordings,m.CatalogUnavailable)
    assert len(songs)==1 and r.matches(songs[0],'NP') and not warnings
    assert seen[0]['inc']=='artist-credits' # releases is invalid for recording browse.
    assert cache.read_index()[songs[0]['id']]['regional_evidence']
    assert 'fit' not in songs[0]

def test_outage_returns_verified_regional_cache_not_arbitrary_global():
    cache.remember([song(1,True),song(2)])
    def fail(*a,**k):raise m.CatalogUnavailable('Busy')
    songs,warnings=r.discover_region('NP',{},fail,fail,m.recordings,m.CatalogUnavailable)
    assert [s['id'] for s in songs]==[song(1)['id']] and songs[0]['_catalog_cached'] and warnings
    songs,warnings=r.discover_region('JP',{},fail,fail,m.recordings,m.CatalogUnavailable)
    assert not songs and 'no available recordings' in warnings[-1]

def test_regional_blend_respects_genre_and_keeps_global_variety():
    local=[song(n,True) for n in range(1,5)];glob=[song(n) for n in range(5,10)]
    ranked=m.fallback_rank(glob,5)
    result=r.blend(ranked,local+glob,5,'NP',{})
    assert len(result)==5 and sum(r.matches(s,'NP') for s in result)==3
    assert len({s['id'] for s in result})==5
    assert all('fit' not in s for s in result)
    result=r.blend(ranked,local+glob,5,'NP',{'genre':'metal'})
    assert result==ranked
    assert r.blend(ranked,local+glob,5,None,{})==ranked

def test_new_general_fetch_does_not_erase_regional_evidence():
    cache.remember([song(1,True)]);cache.remember([song(1)])
    assert r.matches(cache.read_index()[song(1)['id']],'NP')

def test_location_endpoint_passes_country_to_discovery(monkeypatch):
    monkeypatch.setattr(web,'location_context',lambda p:{'context':{'weather':'clear'},'region':{'country_code':'NP'}})
    seen=[]
    def recommend(payload,plan):seen.append(payload);return {'ok':True}
    monkeypatch.setattr(web.reccobeats,'real_recommend',recommend)
    web.dispatch('/api/test/location',{'location':'Kathmandu'})
    assert seen[0]['region']['country_code']=='NP'

def test_regional_and_global_results_keep_exclusions(monkeypatch):
    monkeypatch.setattr(r,'discover_region',lambda *a:([song(1,True,'metal'),song(2,True,'pop')],[]))
    monkeypatch.setattr(m,'discover',lambda *a:([song(3,False,'pop')],[]))
    result=m.real_recommend({'request':'happy pop, no metal','provider':'rules','region':{'country_code':'NP'}},web.recommend)
    assert result['ok'] and result['regional']['regional_tracks']==1
    assert all('metal' not in s['genre'] for s in result['recommendations'])
    assert not result['regional']['language_verified']

def test_distinct_regions_change_candidate_pools_with_identical_weather(monkeypatch):
    def regional(country,*args):return ([song(1,True)] if country=='NP' else []),[]
    monkeypatch.setattr(r,'discover_region',regional)
    monkeypatch.setattr(m,'discover',lambda *a:([song(n) for n in range(5,10)],[]))
    payload={'request':'happy pop music','provider':'rules','context':{'weather':'clear','time_of_day':'night'}}
    nepal=m.real_recommend({**payload,'region':{'country_code':'NP'}},web.recommend)
    australia=m.real_recommend({**payload,'region':{'country_code':'AU'}},web.recommend)
    assert nepal['regional']['regional_tracks']==1 and australia['regional']['regional_tracks']==0
    assert nepal['recommendations']!=australia['recommendations']

def test_regional_blend_prefers_artist_variety():
    local=[song(n,True) for n in range(1,5)]
    local[1]['artist']=local[0]['artist']
    picks=r.blend([],local+[song(5),song(6)],5,'NP',{})
    assert len({s['artist'] for s in picks[:3]})==3


def test_malformed_reverse_response_preserves_unknown_country():
    assert weather.country_for_coordinates(10,10,lambda url:{'address':None}) is None
