"""MusicBrainz metadata, context discovery, search, service limits and grounding."""
import io
import json
from urllib.error import HTTPError
import pytest
from src import music_catalog as music
from src import web

ID='f7f7f7f7-1111-4111-8111-111111111111'

def song(id=ID,title='A Real Song',artist='An Artist',tags=None):
    return {'id':id,'title':title,'artist':artist,'album':'Album','genre':'Pop','tags':tags or [],
        'source':'musicbrainz','energy':None,'mood':None,'features_measured':False,
        'source_url':'https://musicbrainz.org/recording/'+id}


def test_title_and_artist_have_separate_search_fields():
    query=music.text_query('Blinding Lights by The Weeknd')
    assert 'recording:"Blinding Lights"' in query and 'artist:"The Weeknd"' in query
    query=music.text_query('Blinding Lights The Weeknd')
    assert '(recording:"Blinding Lights" AND artist:"The Weeknd")' in query


def test_query_text_is_escaped_as_literal():
    assert '\\"' in music.quoted('a" OR tag:metal')
    assert music.quoted('AND')=='"AND"'


def test_musicbrainz_metadata_normalization_and_no_invented_audio():
    raw={'id':ID,'title':'Song','length':210000,'score':100,
         'artist-credit':[{'name':'Artist A','joinphrase':' & '},{'artist':{'name':'Artist B'}}],
         'releases':[{'title':'Album'}],'tags':[{'name':'Ambient','count':3}]}
    songs=music.recordings({'recordings':[raw,raw,{'id':'invalid','title':'Fake'}]})
    assert len(songs)==1
    assert songs[0]['artist']=='Artist A & Artist B'
    assert songs[0]['tags']==['ambient']
    assert songs[0]['energy'] is None and songs[0]['preview_url'] is None
    assert songs[0]['source']=='musicbrainz' and songs[0]['id']==ID


def test_context_changes_queries_instead_of_reusing_artist_pools():
    rain={'weather':'rain','season':'winter','time_of_day':'night','temperature_c':2}
    sun={'weather':'clear','season':'summer','time_of_day':'afternoon','temperature_c':32}
    assert music.retrieval_queries({'energy':.5},rain)!=music.retrieval_queries({'energy':.5},sun)
    assert music.tag_weights({},rain)!=music.tag_weights({},sun)
    assert all('tag:' in q and 'artist:' not in q for q in music.retrieval_queries({},rain))


def test_discovery_queries_tags_and_uses_community_metadata(monkeypatch):
    calls=[]
    def fetch(query,limit):
        calls.append(query)
        return {'recordings':[{'id':ID,'title':'Song','artist-credit':[{'name':'Artist'}],'tags':[{'name':'ambient'}]}]}
    monkeypatch.setattr(music,'mb_json',fetch)
    songs,warnings=music.discover({'mood':'calm','energy':.3},{'weather':'rain'})
    assert songs and not warnings and all('tag:' in q for q in calls)
    assert all(s['energy'] is None for s in songs)


def test_duplicate_album_versions_are_removed():
    assert len(music.deduplicate([song('1'),song('2'),song('3',title='Other Track')]))==2


def test_model_cannot_invent_tracks_or_invalid_fit(monkeypatch):
    def generate(prompt,output_schema=None):
        assert 'environment' in prompt
        return json.dumps({'tracks':[{'id':'invented','fit':1,'reason':'Fake'},
            {'id':ID,'fit':.8,'reason':'Relaxed musical fit.'},
            {'id':ID,'fit':.9,'reason':'Duplicate'}, {'id':'2','fit':2,'reason':'Invalid'}]})
    monkeypatch.setattr(music,'codex_generate',generate)
    ranked=music.rank_with_codex('calm music',{},[song(),song('2')],5,{'weather':'rain'})
    assert len(ranked)==1 and ranked[0]['id']==ID and ranked[0]['energy'] is None


def test_offline_retrieval_does_not_invent_fit_scores():
    ranked=music.fallback_rank([song('1'),song('2',artist='Another Artist')],2)
    assert all('fit' not in item and item['energy'] is None for item in ranked)
    assert 'not measured' in ranked[0]['reasons']


def test_real_title_search_uses_api_metadata(monkeypatch):
    monkeypatch.setattr(music,'search_tracks',lambda query,**kw:[song(ID,'Actual Track','Actual Artist')])
    result=music.real_recommend({'request':'Actual Track','search_mode':'title'},web.recommend)
    assert result['catalog_source']=='musicbrainz'
    assert result['recommendations'][0]['title']=='Actual Track'
    assert result['recommendations'][0]['id']==ID


def test_catalog_failure_never_substitutes_old_songs(monkeypatch):
    def fail(*args,**kwargs):raise music.CatalogUnavailable('Unavailable')
    monkeypatch.setattr(music,'search_tracks',fail)
    with pytest.raises(music.CatalogUnavailable):
        music.real_recommend({'request':'some track','search_mode':'title'},web.recommend)


def test_offline_recommendation_preserves_context(monkeypatch):
    seen=[]
    def discover(profile,environment):seen.append(environment);return [song()],[]
    monkeypatch.setattr(music,'discover',discover)
    result=music.real_recommend({'request':'calm music','context':{'weather':'rain'},'provider':'rules'},web.recommend)
    assert result['ok'] and result['catalog_source']=='musicbrainz'
    assert seen==[{'weather':'rain'}] and result['environment']['weather']=='rain'
    assert result['recommendations'][0]['id']==ID and 'fit' not in result['recommendations'][0]


def test_rank_failure_is_labeled(monkeypatch):
    monkeypatch.setattr(web,'codex_generate',lambda prompt:json.dumps({'mood':'calm','energy':.3}))
    monkeypatch.setattr(music,'discover',lambda profile,environment:([song()],[]))
    def fail(*args):raise RuntimeError('Unavailable')
    monkeypatch.setattr(music,'rank_with_codex',fail)
    result=music.real_recommend({'request':'calm music','provider':'codex'},web.recommend)
    assert result['provider']=='rules' and any('unavailable' in w for w in result['warnings'])


def test_default_route_uses_reccobeats(monkeypatch):
    monkeypatch.setattr(web.reccobeats,'real_recommend',lambda payload,plan:{'catalog_source':'reccobeats'})
    assert web.dispatch('/api/recommend',{'request':'calm music'})['catalog_source']=='reccobeats'


def test_busy_service_respects_retry_and_reports_failure(monkeypatch):
    pauses=[];calls=[]
    def fail(request,timeout):
        calls.append(request)
        raise HTTPError(request.full_url,503,'Busy',{'Retry-After':'2'},None)
    monkeypatch.setattr(music,'urlopen',fail)
    monkeypatch.setattr(music.time,'sleep',lambda n:pauses.append(n))
    monkeypatch.setattr(music,'_CACHE',{})
    monkeypatch.setattr(music,'_LAST_REQUEST',0)
    with pytest.raises(music.CatalogUnavailable,match='busy'):
        music.mb_json('unique-busy-test')
    assert len(calls)==2 and 2 in pauses
    assert 'User-agent' in calls[0].headers


def test_successful_responses_are_cached(monkeypatch):
    calls=[]
    def fetch(request,timeout):
        calls.append(request);return io.BytesIO(b'{"recordings":[]}')
    monkeypatch.setattr(music,'urlopen',fetch)
    monkeypatch.setattr(music,'_CACHE',{})
    monkeypatch.setattr(music,'_LAST_REQUEST',0)
    music.mb_json('cache-test');music.mb_json('cache-test')
    assert len(calls)==1


def test_busy_broad_query_uses_a_bounded_same_provider_tag_fallback(monkeypatch):
    calls=[]
    def fetch(query,limit):
        calls.append(query)
        if query.startswith('('):raise music.CatalogUnavailable('Busy')
        return {'recordings':[{'id':ID,'title':'Song','artist-credit':[{'name':'Artist'}],'tags':[{'name':'ambient'}]}]}
    monkeypatch.setattr(music,'mb_json',fetch)
    songs,warnings=music.discover({'mood':'calm','energy':.3},{'weather':'rain'})
    assert songs and len(calls)==2 and calls[1]=='tag:"ambient"'
    assert any('narrower' in w for w in warnings)


def test_live_location_endpoint_defaults_to_the_codex_model(monkeypatch):
    monkeypatch.setattr(web,'location_context',lambda payload:{'context':{'weather':'clear'}})
    monkeypatch.setattr(web.reccobeats,'real_recommend',lambda payload,plan:{'provider':payload['provider']})
    result=web.dispatch('/api/test/location',{'location':'Chicago, US'})
    assert result['recommendation']['provider']=='codex'


def test_artwork_prefers_release_group_then_edition_and_validates_ids():
    group='22222222-2222-4222-8222-222222222222'
    urls=music.artwork_candidates([{'id':ID,'release-group':{'id':group,'primary-type':'Album'}},
        {'id':'invalid','release-group':{'id':'../../bad'}}])
    assert urls==[f'https://coverartarchive.org/release-group/{group}/front-250',f'https://coverartarchive.org/release/{ID}/front-250']


def test_recordings_expose_cover_candidates_without_extra_metadata_requests():
    raw={'id':ID,'title':'Song','artist-credit':[{'name':'Artist'}],
         'releases':[{'id':ID,'title':'Album'}]}
    result=music.recordings({'recordings':[raw]})[0]
    assert result['artwork_url']==f'https://coverartarchive.org/release/{ID}/front-250'
    assert result['artwork_candidates']==[result['artwork_url']]


def test_missing_covers_remain_optional():
    result=music.recordings({'recordings':[{'id':ID,'title':'Song','artist-credit':[{'name':'Artist'}]}]})[0]
    assert result['artwork_url'] is None and result['artwork_candidates']==[]
