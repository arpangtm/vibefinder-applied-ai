"""Deterministic weather integration and provider failure checks; no paid calls."""
from datetime import datetime, timezone
import json
from types import SimpleNamespace
import pytest
from src import weather
from src import web
from src import codex_planner


def weather_data(offset=0, zone='UTC'):
    return {'current':{'temperature_2m':12.0,'weather_code':61,'time':'2026-11-20T00:00'},
            'timezone':zone,'utc_offset_seconds':offset}


def test_local_day_month_and_season_use_location_not_server_clock():
    # December in Sydney while UTC is still November; southern summer, local morning.
    now=datetime(2026,11,30,22,0,tzinfo=timezone.utc)
    result=weather.context_from_weather(weather_data(39600,'Australia/Sydney'),-33.87,'Sydney',now)
    assert result['local_time'].startswith('2026-12-01T09:00')
    assert result['context']['time_of_day']=='morning'
    assert result['context']['season']=='summer'
    assert result['context']['weather']=='rain'


def test_northern_hemisphere_and_midnight_boundary():
    now=datetime(2026,12,1,2,0,tzinfo=timezone.utc)
    result=weather.context_from_weather(weather_data(-21600,'America/Chicago'),41.88,'Chicago',now)
    assert result['local_time'].startswith('2026-11-30T20:00')
    assert result['context']['season']=='autumn'
    assert result['context']['time_of_day']=='evening'


def test_city_resolves_then_fetches_weather_without_exposing_coordinates():
    calls=[]
    def fetch(url):
        calls.append(url)
        if 'geocoding-api' in url:
            return {'results':[{'name':'Sydney','admin1':'New South Wales','country_code':'AU','latitude':-33.8688,'longitude':151.2093}]}
        return weather_data(39600,'Australia/Sydney')
    result=weather.location_context({'location':'Sydney, AU'},fetch=fetch)
    assert len(calls)==2 and 'countryCode=AU' in calls[0]
    assert 'latitude=-33.87' in calls[1]
    assert result['location']=='Sydney, New South Wales, AU'
    assert 'latitude' not in json.dumps(result) and 'longitude' not in json.dumps(result)


@pytest.mark.parametrize('payload',[{},[],{'latitude':91,'longitude':0},{'latitude':False,'longitude':0},{'latitude':float('nan'),'longitude':0},{'latitude':0},{'location':'x'}])
def test_invalid_location_rejected_before_network(payload):
    with pytest.raises(ValueError):
        weather.resolve_location(payload,fetch=lambda url:pytest.fail('No network request expected'))


def test_missing_city_and_incomplete_weather():
    with pytest.raises(ValueError,match='not found'):
        weather.resolve_location({'location':'NoSuchPlace'},fetch=lambda url:{})
    with pytest.raises(weather.WeatherUnavailable):
        weather.context_from_weather({},0,'Test')
    with pytest.raises(weather.WeatherUnavailable):
        weather.context_from_weather(weather_data(999999),0,'Test')


def test_test_endpoint_resolves_context_before_recommendation(monkeypatch):
    context={'weather':'rain','season':'winter','time_of_day':'night','temperature_c':3}
    monkeypatch.setattr(web,'location_context',lambda payload:{'context':context,'location':'Test'})
    result=web.dispatch('/api/test/location',{'location':'Chicago, US','catalog':'local'})
    assert result['recommendation']['ok']
    assert result['recommendation']['environment']==context
    assert result['recommendation']['provider']=='rules'


def test_weather_changes_open_request_ranking_through_endpoint(monkeypatch):
    def resolve(payload):
        return {'context':{'weather':payload['location'],'time_of_day':'night'},'location':'Test'}
    monkeypatch.setattr(web,'location_context',resolve)
    rain=web.dispatch('/api/test/location',{'location':'rain','catalog':'local'})
    sun=web.dispatch('/api/test/location',{'location':'clear','catalog':'local'})
    assert rain['recommendation']['profile']['energy'] < sun['recommendation']['profile']['energy']
    assert rain['recommendation']['recommendations'] != sun['recommendation']['recommendations']


def test_codex_planner_integrates_language_profile(monkeypatch):
    monkeypatch.setattr(web,'codex_generate',lambda prompt:json.dumps({'mood':'chill','energy':.3}))
    result=web.recommend({'request':'music for a quietly triumphant walk home','provider':'codex'})
    assert result['provider']=='codex' and result['profile']['energy']==.3
    assert result['recommendations']


def test_codex_failure_falls_back_to_rules(monkeypatch):
    def fail(prompt): raise RuntimeError('Usage exhausted')
    monkeypatch.setattr(web,'codex_generate',fail)
    result=web.recommend({'request':'calm music','provider':'codex'})
    assert result['ok'] and result['provider']=='rules'
    assert any('failed' in warning for warning in result['warnings'])


def test_codex_adapter_structured_output_and_no_api_key_forwarding(monkeypatch):
    monkeypatch.setattr(codex_planner.shutil,'which',lambda name:'/usr/local/bin/codex')
    monkeypatch.setenv('OPENAI_API_KEY','fake-test-key')
    monkeypatch.setenv('CODEX_API_KEY','fake-test-key')
    def run(command,**kwargs):
        assert 'OPENAI_API_KEY' not in kwargs['env'] and 'CODEX_API_KEY' not in kwargs['env']
        assert '--ignore-user-config' in command and '--ephemeral' in command
        assert 'features.shell_tool=false' in command and 'read-only' in command
        output=command[command.index('--output-last-message')+1]
        from pathlib import Path
        Path(output).write_text('{"mood":"calm","energy":null,"exclude_genres":[]}')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(codex_planner.subprocess,'run',run)
    result=json.loads(codex_planner.codex_generate('unique-test-profile'))
    assert result=={'mood':'calm','exclude_genres':[]}


def test_compact_weather_fallback_on_overloaded_current_endpoint():
    calls=[]
    def fetch(url):
        calls.append(url)
        if 'current_weather=true' not in url:
            raise weather.WeatherUnavailable('Overloaded')
        return {'current_weather':{'temperature':17.8,'weathercode':0,'time':'2026-11-20T13:00'},
                'timezone':'America/Chicago','utc_offset_seconds':-21600}
    result=weather.location_context({'latitude':41.88,'longitude':-87.63},fetch=fetch)
    assert len(calls)==3 and result['context']['weather']=='clear'
    assert result['region']['country_code'] is None  # failed reverse lookup is nonfatal
    assert result['context']['temperature_c']==17.8
