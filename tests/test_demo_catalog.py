"""Checks for the prepared real catalog shipped with the offline demo."""
import json,re,time,statistics
from pathlib import Path
from uuid import UUID
from src import demo


def test_real_catalog_has_all_five_language_pools():
    demo.bootstrap.cache_clear();data=demo.bootstrap();songs=data['catalog']['songs']
    for lang in ['ne','hi','ja','pt','de']:
        assert 50<=sum(s['language']==lang for s in songs)<=100
    assert len({s['id'] for s in songs})==len(songs)
    for song in songs:
        UUID(song['id']);assert song['source']=='reccobeats'
        assert re.fullmatch(r'https://open\.spotify\.com/track/[A-Za-z0-9]{22}',song['source_url'])
        assert all(0<=song['audio_features'][key]<=1 for key in ['energy','valence','acousticness'])
        assert 'not independently verified' in song['language_source']
        assert 'fit' not in song and 'request' not in song


def test_demo_artwork_is_local_and_never_a_live_artwork_proxy():
    data=demo.bootstrap()
    for song in data['catalog']['songs']:
        url=song['artwork_url']
        if url:
            assert url.startswith('/demo-assets/')
            assert (demo.DATA/'artwork'/url.split('/')[-1]).is_file()
    script=(Path(__file__).resolve().parent.parent/'web/demo.js').read_text()
    assert "fetch('/api/demo/bootstrap')" in script
    assert script.count('fetch(')==1
    assert 'geolocation' not in script and '/api/recommend' not in script and '/api/artwork' not in script


def test_real_language_pools_and_vibe_changes_are_useful():
    demo.bootstrap.cache_clear()
    for city in ['kathmandu','mumbai','tokyo','rio','berlin']:
        calm=demo.recommend({'location_id':city,'request':'calm acoustic music','language':'auto'})
        energy=demo.recommend({'location_id':city,'request':'fun exciting full of energy songs','language':'auto'})
        assert calm['ok'] and energy['ok'] and len(calm['recommendations'])==5
        mean=lambda r:statistics.mean(s['audio_features']['energy'] for s in r['recommendations'])
        assert mean(energy)>mean(calm)+.15
        assert calm['regional']['regional_tracks']==3
        assert calm['external_requests']==0 and not calm['surroundings']['weather_live']


def test_prepared_recommendation_is_subsecond():
    demo.bootstrap.cache_clear();durations=[]
    for n in range(50):
        start=time.perf_counter();result=demo.recommend({'location_id':['tokyo','berlin','rio','mumbai','kathmandu'][n%5],'request':'happy energetic music'});durations.append(time.perf_counter()-start)
        assert result['ok']
    assert max(durations)<1
