import json
from datetime import datetime,timezone
from pathlib import Path
import subprocess
import pytest
from src import demo,web

@pytest.fixture
def prepared(monkeypatch,tmp_path):
    locations=[]
    for city,country,lang,zone,south in [('kathmandu','NP','ne','Asia/Kathmandu',False),('mumbai','IN','hi','Asia/Kolkata',False),('tokyo','JP','ja','Asia/Tokyo',False),('rio','BR','pt','America/Sao_Paulo',True),('berlin','DE','de','Europe/Berlin',False)]:
        locations.append({'id':city,'name':city.title()+', '+country,'country_code':country,'timezone':zone,'southern':south,'languages':[lang],'snapshot':{'weather':'rain','temperature_c':15,'observed_at':'2026-11-30T12:00','captured_at':'2026-11-30T12:00Z'}})
    songs=[]
    for li,lang in enumerate(['ne','hi','ja','pt','de','en']):
        for n in range(12):
            songs.append({'id':f'00000000-0000-4000-8000-{li*100+n:012d}','title':f'Song {li} {n}','artist':f'Artist {li} {n%4}','primary_artist':f'Artist {li} {n%4}','language':lang,'demo_tags':['calm','acoustic','folk'] if n<6 else ['energetic','happy','rock'],
                'audio_features':{'energy':.15 if n<6 else .9,'valence':.3 if n<6 else .85,'acousticness':.9 if n<6 else .1},'artwork_url':None,'source':'reccobeats'})
    (tmp_path/'catalog.json').write_text(json.dumps({'songs':songs}));(tmp_path/'locations.json').write_text(json.dumps(locations))
    lex=Path(__file__).resolve().parent.parent/'assets/demo/lexicon.json';(tmp_path/'lexicon.json').write_text(lex.read_text())
    monkeypatch.setattr(demo,'DATA',tmp_path);demo.bootstrap.cache_clear()
    yield demo.bootstrap()
    demo.bootstrap.cache_clear()


def test_demo_never_calls_live_services_or_codex(prepared,monkeypatch):
    def forbidden(*a,**k):pytest.fail('Instant mode must not call live services or a subprocess')
    monkeypatch.setattr(web,'location_context',forbidden);monkeypatch.setattr(web,'check_model',forbidden)
    monkeypatch.setattr(web.reccobeats,'real_recommend',forbidden);monkeypatch.setattr(subprocess,'run',forbidden)
    result=web.dispatch('/api/demo/test/location',{'location':'Tokyo','request':'calm acoustic music'})
    assert result['ok'] and result['external_requests']==0
    assert result['environment']['weather_live'] is False
    assert len(result['recommendation']['recommendations'])==5


def test_languages_change_with_location_same_snapshot(prepared):
    ne=demo.recommend({'location_id':'kathmandu','request':'calm music'})
    ja=demo.recommend({'location_id':'tokyo','request':'calm music'})
    assert sum(s['language']=='ne' for s in ne['recommendations'])==3
    assert sum(s['language']=='ja' for s in ja['recommendations'])==3
    assert [s['id'] for s in ne['recommendations']]!=[s['id'] for s in ja['recommendations']]


def test_explicit_language_overrides_location(prepared):
    result=demo.recommend({'location_id':'tokyo','language':'hi','request':'happy energetic music'})
    assert all(s['language']=='hi' for s in result['recommendations'])


def test_vibes_change_energy_without_title_overlap(prepared):
    calm=demo.recommend({'request':'gentle calm acoustic songs','language':'any'})
    party=demo.recommend({'request':'fun exciting full of energy songs','language':'any'})
    mean=lambda result:sum(s['audio_features']['energy'] for s in result['recommendations'])/len(result['recommendations'])
    assert mean(party)>mean(calm)+.5
    assert all('calm' not in s['title'].lower() for s in calm['recommendations'])


def test_exclusions_and_requested_count(prepared):
    result=demo.recommend({'request':'top 3 calm songs no rock','language':'any'})
    assert len(result['recommendations'])==3 and all('rock' not in s['demo_tags'] for s in result['recommendations'])


def test_clock_is_current_even_when_weather_is_old(prepared):
    now=datetime(2026,11,30,22,0,tzinfo=timezone.utc)
    jp=demo.resolve({'location_id':'tokyo'},now)
    br=demo.resolve({'location_id':'rio'},now)
    assert jp['local_time'].startswith('2026-12-01T07:00') and jp['context']['season']=='winter'
    assert br['local_time'].startswith('2026-11-30T19:00') and br['context']['season']=='spring'
    assert jp['observed_at']=='2026-11-30T12:00' and not jp['weather_live']


def test_unknown_city_is_explicit_not_silently_replaced(prepared):
    with pytest.raises(ValueError,match='Prepared demo locations'):demo.resolve({'location':'Sydney'})


def test_title_artist_search_is_local(prepared):
    result=demo.recommend({'search_mode':'title','request':'Song 0 1 by Artist 0 1'})
    assert result['ok'] and result['recommendations'][0]['title']=='Song 0 1'
    assert all(s['artist']=='Artist 0 1' for s in result['recommendations'])


def test_browser_and_json_api_rank_the_same_catalog(prepared,tmp_path):
    engine=Path(__file__).resolve().parent.parent/'web/demo-engine.js'
    path=tmp_path/'bootstrap.json';path.write_text(json.dumps(prepared))
    script="const fs=require('fs'),E=require(process.argv[1]),d=JSON.parse(fs.readFileSync(process.argv[2]));let out=[];for(const c of d.locations)for(const q of ['calm acoustic music','full energy happy songs','study music no rock']){const p={location_id:c.id,request:q};const r=E.recommend(d,p,new Date('2026-11-30T22:00:00Z'));out.push(r.recommendations.map(s=>s.id));}process.stdout.write(JSON.stringify(out));"
    actual=json.loads(subprocess.run(['node','-e',script,str(engine),str(path)],check=True,capture_output=True,text=True).stdout)
    expected=[]
    for city in prepared['locations']:
        for query in ['calm acoustic music','full energy happy songs','study music no rock']:
            r=demo.recommend({'location_id':city['id'],'request':query},datetime(2026,11,30,22,0,tzinfo=timezone.utc));expected.append([s['id'] for s in r['recommendations']])
    assert actual==expected
