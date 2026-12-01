import io
import json
from urllib.error import HTTPError
import pytest
from src import reccobeats as r,regional,web,music_catalog as legacy


def raw(n=1,title='A Known Song',artist='Known Artist',**extra):
    return {'id':f'00000000-0000-4000-8000-{n:012d}','trackTitle':title,'artists':[{'id':f'00000000-0000-4000-8001-{n:012d}','name':artist}],
        'href':'https://open.spotify.com/track/'+'A'*22,'durationMs':210000,'availableCountries':'NP,IN,JP,US','popularity':50,**extra}


def base(payload):
    return {'ok':True,'request':payload.get('request','music'),'provider':payload.get('provider','codex'),'planner':'llm','profile':{'k':5,'energy':.3},
        'environment':payload.get('context',{}),'warnings':[],'grounding':[],'trace':[],'recommendations':[]}


def test_availability_countries_never_mean_regional_origin():
    song=r.normalize(raw())
    assert song['source']=='reccobeats' and not song['regional_evidence']
    assert not regional.matches(song,'NP') and not regional.matches(song,'JP')


def test_title_search_requires_requested_artist_not_just_title(monkeypatch):
    monkeypatch.setattr(r,'api',lambda *a,**k:{'content':[raw(),raw(2,artist='Wrong Artist')]})
    songs,warnings=r.search_title('A Known Song by Known Artist')
    assert len(songs)==1 and songs[0]['artist']=='Known Artist' and not warnings


def test_artist_search_fetches_discography(monkeypatch):
    seen=[]
    def api(path,params):
        seen.append(path)
        if path=='track/search':return {'content':[]}
        if path=='artist/search':return {'content':[{'id':'00000000-0000-4000-8000-000000000099','name':'Known Artist'}]}
        return {'content':[raw()]}
    monkeypatch.setattr(r,'api',api)
    songs,_=r.search_title('Known Artist')
    assert songs[0]['title']=='A Known Song' and seen[-1].endswith('/track')


def test_unmatched_ai_song_is_not_shown(monkeypatch):
    monkeypatch.setattr(r,'api',lambda *a,**k:{'content':[raw(artist='Wrong Artist')]})
    assert r.resolve_seed({'title':'A Known Song','artist':'Known Artist','regional':True},'IN') is None


@pytest.mark.parametrize('country',['NP','IN','JP','BR','DE','NG','ZA','FR'])
def test_all_countries_get_fresh_dynamic_regional_seeds(monkeypatch,country):
    observed=[]
    proposals=[{'title':f'Local Song {n}','artist':f'Local Artist {n}','regional':True} for n in range(1,5)]
    proposals += [{'title':'Global Song','artist':'Global Artist','regional':False}]
    def propose(request,profile,context,target):observed.append(target);return proposals
    monkeypatch.setattr(r,'propose',propose)
    def api(path,params=None):
        if path=='track/search':
            proposal=next(p for p in proposals if p['title']==params['searchText']);n=proposals.index(proposal)+1
            return {'content':[raw(n,proposal['title'],proposal['artist'])]}
        if path.endswith('audio-features'):return {'energy':.2,'acousticness':.8}
        return {'content':[raw(8,'Another Global','Other Artist')]}
    monkeypatch.setattr(r,'api',api)
    monkeypatch.setattr(legacy,'rank_with_codex',lambda request,profile,songs,k,environment:songs[-5:])
    result=r.real_recommend({'request':'calm music','provider':'codex','region':{'country_code':country}},base)
    assert observed==[country] and result['ok'] and result['catalog_source']=='reccobeats'
    assert result['regional']['regional_tracks']==3 and not result['regional']['country_verified']
    assert all(s['source']=='reccobeats' for s in result['recommendations'])
    assert all(s.get('audio_features') for s in result['recommendations'])


def test_english_request_overrides_geographic_boost():
    assert regional.target_region({'request':'English songs','region':{'country_code':'NP'}}) is None
    assert regional.target_region({'request':'Japanese music','region':{'country_code':'US'}})=='JP'
    assert regional.target_region({'request':'Hindi songs','region':{'country_code':'JP'}})=='IN'


def test_cache_does_not_store_prompts_context_or_fit_scores():
    song={**r.normalize(raw()),'fit':.9,'reasons':'A user request','context':{'weather':'rain'},'request':'private request'}
    r.remember([song]);saved=json.loads(r.CACHE_PATH.read_text())[0]
    assert not {'request','context','fit','reasons'} & saved.keys()
    assert saved['source']=='reccobeats'
    assert r.read_cache()[song['id']]['_catalog_cached']


def test_outage_returns_only_matching_cached_titles(monkeypatch):
    r.remember([r.normalize(raw())])
    def fail(*a,**k):raise r.CatalogUnavailable('Busy')
    monkeypatch.setattr(r,'api',fail)
    songs,warnings=r.search_title('A Known Song by Known Artist')
    assert songs[0]['_catalog_cached'] and warnings
    with pytest.raises(r.CatalogUnavailable):r.search_title('An Unfetched Song by Another Artist')


def test_audio_features_reject_invalid_values(monkeypatch):
    monkeypatch.setattr(r,'api',lambda *a,**k:{'energy':float('nan'),'valence':2,'tempo':93.182,'acousticness':.856,'danceability':True})
    song=r.enrich(r.normalize(raw()))
    assert song['audio_features']=={'tempo':93.182,'acousticness':.856}
    assert song['feature_source']=='reccobeats'


def test_api_identifies_app_paces_and_caches(monkeypatch):
    calls=[]
    def fetch(req,timeout):calls.append(req);return io.BytesIO(b'{"content":[]}')
    monkeypatch.setattr(r,'urlopen',fetch)
    r.api('track/search',{'searchText':'known'});r.api('track/search',{'searchText':'known'})
    assert len(calls)==1 and 'User-agent' in calls[0].headers


def test_rate_limit_sets_cooldown_without_retry_storm(monkeypatch):
    calls=[]
    def fail(req,timeout):calls.append(req);raise HTTPError(req.full_url,429,'Busy',{},None)
    monkeypatch.setattr(r,'urlopen',fail)
    with pytest.raises(r.CatalogUnavailable):r.api('track/search',{'searchText':'unique'})
    with pytest.raises(r.CatalogUnavailable):r.api('artist/search',{'searchText':'other'})
    assert len(calls)==1


def test_rules_do_not_silently_use_subscription(monkeypatch):
    r.remember([r.normalize(raw())])
    monkeypatch.setattr(r,'propose',lambda *a:pytest.fail('Rules must not call Codex seed discovery'))
    monkeypatch.setattr(r,'api',lambda *a,**k:{'content':[]})
    result=r.real_recommend({'request':'calm music','provider':'rules','region':{'country_code':'JP'}},base)
    assert result['regional']['regional_tracks']==0 and any('No catalog-matched regional' in w for w in result['warnings'])


def test_artwork_uses_only_catalog_spotify_url(monkeypatch):
    r.remember([r.normalize(raw())]);r._ART.clear()
    monkeypatch.setattr(r,'urlopen',lambda req,timeout:io.BytesIO(b'{"thumbnail_url":"https://i.scdn.co/image/known"}'))
    assert r.artwork(raw()['id'])=='https://i.scdn.co/image/known'
    assert r.artwork('../../secret') is None


def test_trace_omits_old_simulated_song_ranking(monkeypatch):
    r.remember([r.normalize(raw())])
    monkeypatch.setattr(r,'api',lambda *a,**k:{'content':[]})
    def plan(payload):return {**base(payload),'provider':'rules','trace':[{'step':'score','detail':'simulated song'},{'step':'plan','detail':'preferences'}]}
    result=r.real_recommend({'request':'calm music','provider':'rules'},plan)
    assert all(step['step']!='score' for step in result['trace'])

def test_native_title_and_romanized_artist_alias_resolve(monkeypatch):
    song=raw(title='死ぬのがいいわ',artist='Fujii Kaze')
    def api(path,params=None):return {'content':[song]}
    monkeypatch.setattr(r,'api',api)
    resolved=r.resolve_seed({'title':'Shinunoga E-Wa','title_aliases':['死ぬのがいいわ'],'artist':'藤井風','artist_aliases':['Fujii Kaze'],'regional':True},'JP')
    assert resolved['title']=='死ぬのがいいわ' and regional.matches(resolved,'JP')


def test_ambiguous_artist_name_does_not_assign_country_to_random_track(monkeypatch):
    def api(path,params=None):
        if path=='track/search':return {'content':[]}
        if path=='artist/search':return {'content':[{'id':raw(1)['id'],'name':'Anri'},{'id':raw(2)['id'],'name':'Anri'}]}
        return {'content':[raw(3,'Unrelated Song','Anri')]}
    monkeypatch.setattr(r,'api',api)
    assert r.resolve_seed({'title':'A Specific Japanese Song','artist':'Anri','regional':True},'JP') is None


def test_two_character_native_title_uses_artist_discography(monkeypatch):
    def api(path,params=None):
        if path=='artist/search':return {'content':[{'id':raw()['id'],'name':'A Known Artist'}]}
        return {'content':[raw(title='花',artist='A Known Artist')]}
    monkeypatch.setattr(r,'api',api)
    value=r.resolve_seed({'title':'花','artist':'A Known Artist','regional':True},'JP')
    assert value and value['title']=='花'

def test_warm_country_reuses_suitable_metadata_without_another_seed_model_call(monkeypatch):
    songs=[]
    for n in range(1,5):
        s=r.normalize(raw(n,artist=f'Regional Artist {n}'))
        s['audio_features']={'energy':.3};s['regional_evidence']=[{'country_code':'DE','basis':'ai-regional-suggestion','country_verified':False}];songs.append(s)
    r.remember(songs)
    monkeypatch.setattr(r,'propose',lambda *a:pytest.fail('Warm compatible regional cache should avoid another discovery call'))
    monkeypatch.setattr(r,'api',lambda *a,**k:{'content':[]})
    monkeypatch.setattr(legacy,'rank_with_codex',lambda request,profile,songs,k,environment:songs[:k])
    result=r.real_recommend({'request':'calm music','provider':'codex','region':{'country_code':'DE'}},base)
    assert result['model_status']['seed_discovery']=='cached_catalog' and result['regional']['regional_tracks']>=3


def test_invalid_cache_shape_does_not_break_requests():
    r.CACHE_PATH.write_text('42')
    assert r.read_cache()=={}
