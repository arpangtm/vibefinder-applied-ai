import json
from types import SimpleNamespace
from src import catalog_cache as cache, music_catalog as music, web, codex_planner as codex

SONG={'source':'musicbrainz','id':'1227659f-a933-4549-8fc4-d839b4cd3d45','title':'Blinding Lights','artist':'The Weeknd','tags':['pop','electronic'],'genre':'pop','fit':.99,'reasons':'old judgment'}

def outage(*args,**kwargs):raise music.CatalogUnavailable('MusicBrainz busy')

def test_persist_real_metadata_without_queries_or_model_judgments(monkeypatch):
    cache.remember([SONG,{**SONG,'source':'itunes'},{**SONG,'id':'fake'}])
    saved=json.loads(cache.CACHE_PATH.read_text())
    assert len(saved)==1 and 'fit' not in saved[0] and 'reasons' not in saved[0]
    assert cache.cached_title('Blinding Lights by The Weeknd')[0]['id']==SONG['id']
    assert not cache.cached_title('Blinding Lights by Wrong Artist')
    assert not cache.cached_title('A title never fetched')
    monkeypatch.setattr(music,'mb_json',outage)
    result=music.real_recommend({'search_mode':'title','request':'Blinding Lights by The Weeknd'},None)
    assert result['ok'] and result['catalog_status']=='cached' and result['warnings']

def test_vibe_outage_uses_matching_actual_tags(monkeypatch):
    cache.remember([SONG]);monkeypatch.setattr(music,'mb_json',outage)
    songs,warnings=music.discover({'genre':'pop'},{})
    assert songs[0]['id']==SONG['id'] and warnings
    with __import__('pytest').raises(music.CatalogUnavailable):music.discover({'genre':'metal'},{})

def test_location_preserves_weather_when_catalog_is_down(monkeypatch):
    environment={'context':{'weather':'clear'},'location':'Kathmandu'}
    monkeypatch.setattr(web,'location_context',lambda _:environment)
    monkeypatch.setattr(web.reccobeats,'real_recommend',outage)
    result=web.dispatch('/api/test/location',{'location':'Kathmandu'})
    assert result['environment']==environment and result['recommendation'] is None
    assert not result['ok'] and result['catalog_error']=='MusicBrainz busy'

def test_live_probe_bypasses_prompt_cache_and_reports_real_failure(monkeypatch):
    monkeypatch.setattr(codex,'codex_status',lambda:{'installed':True,'authentication':'chatgpt'})
    calls=[]
    def generate(prompt,**kwargs):calls.append(kwargs);return '{"mood":"calm"}'
    monkeypatch.setattr(codex,'codex_generate',generate)
    assert codex.check_model()['ok'] and calls==[{'force_refresh':True}]
    monkeypatch.setattr(codex,'codex_generate',lambda *a,**k:(_ for _ in ()).throw(RuntimeError('Usage limit')))
    result=codex.check_model();assert not result['ok'] and result['error']=='Usage limit'

def test_status_separates_login_from_successful_inference(monkeypatch):
    monkeypatch.setattr(codex.shutil,'which',lambda _:'/bin/codex')
    monkeypatch.setattr(codex.subprocess,'run',lambda *a,**k:SimpleNamespace(returncode=0,stdout='',stderr='Logged in using ChatGPT'))
    monkeypatch.setattr(codex,'_HEALTH',{'verified':False,'last_success_at':None})
    status=codex.codex_status();assert status['authentication']=='chatgpt' and not status['verified']
